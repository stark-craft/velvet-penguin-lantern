"""Recommendation orchestration: candidates, score, diversify, explain, serve."""

from __future__ import annotations

import secrets
import datetime as dt
import re
import threading
import copy
import hashlib
import json
from collections import OrderedDict
from typing import Any

from .candidates import article_id, collect_candidates
from .diversity import diversify
from .hooks import ensure_article_hooks
from .preferences import ViewerRepository
from .scoring import score_candidates


CURSOR_VERSION = "fy1"
CURSOR_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{12,80}$")


def encode_cursor(snapshot_id: str, offset: int) -> str:
    return f"{CURSOR_VERSION}.{snapshot_id}.{max(0, int(offset))}"


def parse_cursor(value: str) -> tuple[str, int, bool]:
    """Return snapshot id, offset, and whether this is a legacy numeric cursor."""

    raw = str(value or "").strip()
    if not raw:
        return "", 0, False
    if len(raw) > 256:
        return "", 0, False
    if raw.isdigit():
        return "", min(10_000_000, max(0, int(raw))), True
    parts = raw.split(".")
    if (
        len(parts) == 3
        and parts[0] == CURSOR_VERSION
        and CURSOR_TOKEN_RE.fullmatch(parts[1])
        and parts[2].isdigit()
    ):
        return parts[1], min(10_000_000, max(0, int(parts[2]))), False
    return "", 0, False


def allocate_exclusive_sections(
    page: list[dict[str, Any]],
    fresh: list[dict[str, Any]],
    follow_ups: list[dict[str, Any]],
    exploration: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Build editorial sections without showing one story more than once.

    A story can legitimately qualify as fresh, important, a saved-story follow-up,
    and an exploration pick at the same time. The feed should explain the strongest
    placement once rather than render four duplicate cards. Allocation follows the
    order in which sections are presented to the reader.
    """

    used: set[str] = set()

    def take(candidates: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
        selected: list[dict[str, Any]] = []
        for item in candidates:
            identifier = article_id(item)
            if not identifier or identifier in used:
                continue
            used.add(identifier)
            selected.append(item)
            if limit is not None and len(selected) >= limit:
                break
        return selected

    return {
        "since_last_visit": take(fresh, 4),
        "executive_scan": take(page, 5),
        "followed_updates": take(follow_ups),
        "exploration": take(exploration, 4),
        "more": take(page),
    }


class RecommendationService:
    def __init__(
        self,
        repository: ViewerRepository,
        *,
        exploration_percent: int = 15,
        hooks_enabled: bool = False,
        semantic_affinity_enabled: bool = False,
        ranking_v2: bool = False,
        activity_store_provider=None,
    ):
        self.repository = repository
        self.exploration_percent = max(0, min(50, int(exploration_percent)))
        self.hooks_enabled = bool(hooks_enabled)
        self.semantic_affinity_enabled = bool(semantic_affinity_enabled)
        self.ranking_v2 = bool(ranking_v2)
        self.activity_store_provider = activity_store_provider
        self._snapshot_cache = OrderedDict()
        self._cache_lock = threading.RLock()

    def build_feed(
        self,
        viewer_key: str,
        articles: list[dict[str, Any]],
        saved_items: list[dict[str, Any]],
        *,
        cursor: str = "",
        limit: int = 20,
        viewer_name: str = "",
        entitled_audiences: set[str] | None = None,
        hidden_items=None,
        adaptive=False,
    ) -> dict[str, Any]:
        state = self.repository.read(viewer_key)
        # Explicit content-format opt-in, independent of learned/selected topics.
        # Filter before scoring, pagination and daily-edition generation.
        if (state.get("preferences") or {}).get("show_research_artifacts") is not True:
            articles = [item for item in articles if not (
                isinstance(item, dict) and item.get("content_type") in
                ("repository", "paper", "model", "dataset", "patent")
            )]
        candidates = collect_candidates(
            articles,
            entitled_audiences=entitled_audiences,
        )
        for item in candidates[:2]:
            item.setdefault("institutional_priority", True)
        if self.hooks_enabled:
            candidates = [ensure_article_hooks(item) for item in candidates]
        page_limit = max(1, min(50, int(limit)))
        snapshot_id, offset, legacy_cursor = parse_cursor(cursor)
        snapshot = self.repository.read_feed_snapshot(viewer_key, snapshot_id) if snapshot_id else None
        cursor_reset = bool(cursor and not legacy_cursor and snapshot is None)
        preference_signature = hashlib.sha256(json.dumps(
            [state.get("preferences") or {},bool(state.get("personalization_paused")),
             state.get("timing_resume_at") or "",state.get("search_history_updated_at") or "", bool(adaptive),
             "research-opt-in-v1"],
            sort_keys=True, default=str).encode()).hexdigest()
        if self.ranking_v2 and snapshot and snapshot.get("ranking_context") != preference_signature:
            snapshot = None
            cursor_reset = bool(cursor and not legacy_cursor)
        cache_key = (viewer_key, snapshot_id, preference_signature)
        cached = None
        if self.ranking_v2 and snapshot:
            with self._cache_lock:
                cached = self._snapshot_cache.get(cache_key)
                if cached:
                    self._snapshot_cache.move_to_end(cache_key)
        if cached:
            # Keep the snapshot order and explanations, but use CURRENT
            # eligible article objects so hidden/removed content cannot leak.
            metadata, diagnostics = cached
            ranked = []
            for item in candidates:
                rec = metadata.get(article_id(item))
                if rec is not None:
                    ranked.append({**item, "recommendation": copy.deepcopy(rec)})
        elif self.ranking_v2:
            from .interest_model import score_v2, diversify_v2
            from .reading_signals import reading_signals
            timing = []
            if self.activity_store_provider and not state.get("personalization_paused"):
                try:
                    timing = reading_signals(self.activity_store_provider(), viewer_key,
                                             state, candidates, dt.datetime.now(dt.timezone.utc))
                except Exception:
                    pass  # Analytics is additive; legacy signals remain usable.
            scored, diagnostics = score_v2(candidates, state, saved_items,
                semantic_enabled=self.semantic_affinity_enabled, timing_rows=timing,
                hidden_items=hidden_items, adaptive=adaptive)
            ranked = diversify_v2(scored, self.exploration_percent,
                allow_exploration=not state.get("personalization_paused") and
                    bool((state.get("preferences") or {}).get("surprise_me", True)))
        else:
            scored, diagnostics = score_candidates(
                candidates, state, saved_items,
                semantic_affinity_enabled=self.semantic_affinity_enabled)
            ranked = diversify(scored, exploration_percent=self.exploration_percent)
        if snapshot is None:
            # Invalid/expired cursors restart safely at the first page. Legacy
            # numeric cursors retain their offset while receiving a stable V1
            # cursor for every subsequent request.
            if cursor_reset:
                offset = 0
            snapshot_id = secrets.token_urlsafe(18)
            snapshot_ids = [article_id(item) for item in ranked if article_id(item)]
            snapshot = self.repository.save_feed_snapshot(
                viewer_key,
                snapshot_id,
                snapshot_ids,
                previous_visit_at=str(state.get("last_visit_at") or ""),
                **({"ranking_context":preference_signature} if self.ranking_v2 else {}),
            )
        else:
            snapshot_ids = snapshot.get("article_ids") or []

        if self.ranking_v2 and not cached and len(ranked)<=3000:
            with self._cache_lock:
                self._snapshot_cache[(viewer_key, snapshot_id, preference_signature)] = (
                    {article_id(item): copy.deepcopy(item["recommendation"]) for item in ranked},
                    dict(diagnostics))
                self._snapshot_cache.move_to_end((viewer_key, snapshot_id, preference_signature))
                while len(self._snapshot_cache)>16:
                    self._snapshot_cache.popitem(last=False)
        ranked_by_id = {article_id(item): item for item in ranked if article_id(item)}
        page: list[dict[str, Any]] = []
        # "Opened" is a viewer-specific dossier visit, not a measured read.
        # Recompute from current events even when using a cached ranking snapshot.
        opened_ids = set()
        if not state.get("personalization_paused"):
            opened_ids = {str(event.get("article_id") or "") for event in state.get("events") or []
                          if isinstance(event, dict) and event.get("personalization_eligible") is not False
                          and event.get("action") in {"dossier_open", "dossier_dwell", "source_open"}}
        position = min(max(0, offset), len(snapshot_ids))
        while position < len(snapshot_ids) and len(page) < page_limit:
            identifier = str(snapshot_ids[position])
            position += 1
            item = ranked_by_id.get(identifier)
            if item is not None:
                page.append({**item, "viewer_opened": bool(identifier in opened_ids and
                    item.get("content_type", "news") in (None, "", "news"))})
        next_cursor = encode_cursor(snapshot_id, position) if position < len(snapshot_ids) else None
        preferences = state.get("preferences") or {}
        meaningful = int(diagnostics.get("meaningful_events") or 0)
        sessions = int(diagnostics.get("session_count") or 0)
        if state.get("personalization_paused"):
            mode = "paused"
        elif meaningful >= 5 and sessions >= 2:
            mode = "learned"
        elif preferences.get("completed_at"):
            mode = "configured"
        else:
            mode = "starter"
        feed_request_id = secrets.token_urlsafe(18)
        previous_visit = snapshot.get("previous_visit_at") or state.get("last_visit_at") or ""
        daily = None
        onboarding = None
        served = [article_id(item) for item in page]
        if adaptive and offset == 0:
            from .adaptive import daily_intelligence, onboarding_options, IST
            edition = [ranked_by_id[aid] for aid in snapshot_ids if aid in ranked_by_id]
            now = dt.datetime.now(dt.timezone.utc)
            daily_cutoff = self.repository.daily_visit_cutoff(viewer_key, now.astimezone(IST).date().isoformat())
            daily = daily_intelligence(edition, state, daily_cutoff, now)
            onboarding = onboarding_options(candidates)
            served.extend(article_id(item) for section in daily["sections"].values() for item in section)
        self.repository.mark_served(viewer_key, list(dict.fromkeys(served)), feed_request_id)
        follow_ups = [item for item in page if "saved_follow_up" in (item.get("recommendation") or {}).get("reason_codes", [])]
        exploration = [
            item for item in page
            if (item.get("recommendation") or {}).get("exploration_slot")
        ]
        try:
            previous_time = dt.datetime.fromisoformat(str(previous_visit).replace("Z", "+00:00"))
            if previous_time.tzinfo is None:
                previous_time = previous_time.replace(tzinfo=dt.timezone.utc)
        except (TypeError, ValueError):
            previous_time = None
        fresh = []
        for item in page:
            try:
                published = dt.datetime.fromisoformat(
                    str(item.get("date") or item.get("published") or "").replace("Z", "+00:00")
                )
                if published.tzinfo is None:
                    published = published.replace(tzinfo=dt.timezone.utc)
            except (TypeError, ValueError):
                published = None
            recommendation = item.get("recommendation") or {}
            unseen = not recommendation.get("seen_before")
            if unseen and (
                (previous_time and published and published > previous_time)
                or item.get("is_fresh")
                or (not previous_time and "fresh" in recommendation.get("reason_codes", []))
            ):
                fresh.append(item)
        return {
            "status": "success",
            "ranking_version": "for-you-v3" if adaptive else ("for-you-v2" if self.ranking_v2 else "for-you-v1"),
            **({"daily_intelligence": daily, "onboarding": onboarding} if daily is not None else {}),
            "feed_request_id": feed_request_id,
            "mode": mode,
            "viewer_name": viewer_name,
            "confidence": diagnostics.get("behavior_confidence", 0.0),
            "personalization_paused": bool(state.get("personalization_paused")),
            "last_visit_at": previous_visit,
            "items": page,
            "cursor": next_cursor,
            "cursor_version": CURSOR_VERSION,
            "cursor_reset": cursor_reset,
            "total": len(snapshot_ids),
            "counts": {
                "new_since_last_visit": len(fresh),
                "follow_up": len(follow_ups),
                "exploration": len(exploration),
            },
            "sections": allocate_exclusive_sections(page, fresh, follow_ups, exploration),
            "diagnostics": diagnostics,
        }
