"""Atomic per-viewer preferences, events, and served-state persistence."""

from __future__ import annotations

import datetime as dt
import threading
from pathlib import Path
from typing import Any

from core.storage import JsonStore


TOPICS = {
    "ai_models": "AI Models and Agents",
    "devices_displays": "Devices, Displays and Smart Home",
    "semiconductors": "Semiconductors and Compute",
    "robotics": "Robotics and Automation",
    "cloud_security": "Cloud, Enterprise and Security",
    "policy_markets": "Policy, Markets and Regulation",
    "broadcast": "Broadcast, Media and Distribution",
    "samsung_competitors": "Samsung and Competitor Moves",
}
OUTCOMES = {
    "product_launches": "Product launches",
    "competitive_moves": "Competitive moves",
    "regulation": "Regulation",
    "research": "Research breakthroughs",
    "partnerships_investment": "Partnerships and investment",
    "market_shifts": "Market shifts",
    "risks_incidents": "Risks and incidents",
    "saved_followups": "Follow-ups to saved stories",
}
SOURCE_FAMILIES = {
    "primary": "Official and primary sources",
    "research": "Research and standards bodies",
    "tech_press": "Independent technology press",
    "business_press": "Business and financial press",
    "industry_trade": "Industry and trade press",
    "public_sector": "Regulatory and public-sector sources",
    "india_regional": "India and regional sources",
}
REGIONS = {
    "global": "Global",
    "local": "India / Local",
    "balanced": "Balanced",
}

ALLOWED_EVENTS = {
    "qualified_impression",
    "research_open",
    "daily_briefing_open",
    "dossier_open",
    "dossier_dwell",
    "source_open",
    "save",
    "unsave",
    "select",
    "approve",
    "interested",
    "not_interested",
    "less_like_this",
    "hide",
    "why_this_story_open",
    "interest_edit",
    "feed_refresh",
    "search_intent",
    "search",
}
MEANINGFUL_EVENTS = ALLOWED_EVENTS - {"qualified_impression", "feed_refresh", "daily_briefing_open"}


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def empty_state() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "preferences": {
            "topics": [],
            "outcomes": [],
            "source_families": [],
            "regions": ["balanced"],
            "surprise_me": True,
            "show_research_artifacts": False,
            "completed_at": "",
            "professional_worlds": [],
            "onboarding_story_ids": [],
            "onboarding_topics": [],
            "onboarding_outcomes": [],
            "onboarding_families": [],
            "remember_search_history": True,
        },
        "events": [],
        "served": {},
        "feed_snapshots": {},
        "last_visit_at": "",
        "daily_edition_anchor": {},
        "personalization_paused": False,
        "reaction_events": {},
        "migration": {},
        "search_history": [],
        "search_history_updated_at": "",
    }


def taxonomy() -> dict[str, list[dict[str, str]]]:
    def options(values: dict[str, str]) -> list[dict[str, str]]:
        return [{"id": key, "label": label} for key, label in values.items()]
    return {
        "topics": options(TOPICS),
        "outcomes": options(OUTCOMES),
        "source_families": options(SOURCE_FAMILIES),
        "regions": options(REGIONS),
    }


def sanitize_preferences(payload: dict[str, Any]) -> dict[str, Any]:
    def keep(values: Any, allowed: dict[str, str]) -> list[str]:
        if not isinstance(values, list):
            return []
        return list(dict.fromkeys(str(value) for value in values if str(value) in allowed))
    base: dict[str, Any] = {}
    if "topics" in payload:
        base["topics"] = keep(payload.get("topics"), TOPICS)
    if "outcomes" in payload:
        base["outcomes"] = keep(payload.get("outcomes"), OUTCOMES)
    if "source_families" in payload:
        base["source_families"] = keep(payload.get("source_families"), SOURCE_FAMILIES)
    if "regions" in payload:
        regions = keep(payload.get("regions"), REGIONS) or ["balanced"]
        base["regions"] = regions
    if "surprise_me" in payload:
        base["surprise_me"] = bool(payload.get("surprise_me"))
    if "show_research_artifacts" in payload:
        # Inferred interests and older profiles never opt in automatically.
        base["show_research_artifacts"] = payload["show_research_artifacts"] is True
    from .adaptive import WORLDS
    if "professional_worlds" in payload:
        base["professional_worlds"] = keep(payload["professional_worlds"], WORLDS)
    for field, allowed in (("onboarding_topics", TOPICS), ("onboarding_outcomes", OUTCOMES), ("onboarding_families", SOURCE_FAMILIES)):
        if field in payload:
            base[field] = keep(payload[field], allowed)
    if "onboarding_story_ids" in payload:
        import re
        ids = payload["onboarding_story_ids"]
        base["onboarding_story_ids"] = list(dict.fromkeys(v for v in ids if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{24}", v)))[:12] if isinstance(ids, list) else []
    # remember_search_history is server-authoritative, default true
    if "remember_search_history" in payload:
        base["remember_search_history"] = bool(payload.get("remember_search_history"))
    elif "rememberSearchHistory" in payload:
        base["remember_search_history"] = bool(payload.get("rememberSearchHistory"))
    return base


class ViewerRepository:
    def __init__(self, root: Path, *, window_days: int = 30, max_events: int = 1200):
        self.root = Path(root)
        self.window_days = max(1, int(window_days))
        self.max_events = max(100, int(max_events))
        self._stores: dict[str, JsonStore] = {}
        self._stores_lock = threading.RLock()

    def _store(self, viewer_key: str) -> JsonStore:
        safe_key = "".join(char for char in str(viewer_key) if char.isalnum())[:128]
        with self._stores_lock:
            if safe_key not in self._stores:
                self._stores[safe_key] = JsonStore(
                    self.root / f"{safe_key}.json",
                    empty_state,
                )
            return self._stores[safe_key]

    def read(self, viewer_key: str) -> dict[str, Any]:
        state = self._store(viewer_key).read()
        baseline = empty_state()
        if not isinstance(state, dict):
            return baseline
        baseline.update(state)
        baseline["preferences"] = {**empty_state()["preferences"], **(state.get("preferences") or {})}
        return baseline

    def update_preferences(self, viewer_key: str, payload: dict[str, Any], *, complete: bool | None = None) -> dict[str, Any]:
        cleaned = sanitize_preferences(payload)
        now = utcnow().isoformat(timespec="seconds")
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            current = {**empty_state(), **(state if isinstance(state, dict) else {})}
            previous = current.get("preferences") if isinstance(current.get("preferences"), dict) else {}
            prev_remember = bool(previous.get("remember_search_history", True))
            # merge only provided fields, preserve omitted
            current["preferences"] = {**previous, **cleaned, "updated_at": now}
            if any(previous.get(k) != v for k,v in cleaned.items()):
                current["feed_snapshots"] = {}
            if complete is True:
                current["preferences"]["completed_at"] = now
            elif complete is False:
                current["preferences"]["completed_at"] = ""
            # Turning off must purge search-derived events and history; turning back on must not resurrect
            new_remember = bool(current["preferences"].get("remember_search_history", True))
            if prev_remember and not new_remember:
                current["search_history"] = []
                current["search_history_updated_at"] = now
                events = current.get("events") if isinstance(current.get("events"), list) else []
                current["events"] = [e for e in events if str(e.get("action") or "") not in {"search_intent", "search"}]
            return current
        return self._store(viewer_key).update(updater)

    def record_search_query(self, viewer_key: str, query: str) -> dict[str, Any]:
        clean = " ".join(str(query or "").strip().split())[:120]
        if not clean or len(clean) < 2:
            return self.read(viewer_key)
        now = utcnow().isoformat(timespec="seconds")
        lower = clean.casefold()
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            current = {**empty_state(), **(state if isinstance(state, dict) else {})}
            prefs = current.get("preferences") if isinstance(current.get("preferences"), dict) else {}
            if not bool(prefs.get("remember_search_history", True)):
                return current
            history = current.get("search_history") if isinstance(current.get("search_history"), list) else []
            # normalize, length-limit, deduplicate, bound 12 unique
            filtered = [h for h in history if str(h.get("query") or "").casefold() != lower]
            entry = {"query": clean, "saved_at": now}
            filtered.insert(0, entry)
            current["search_history"] = filtered[:12]
            current["search_history_updated_at"] = now
            return current
        return self._store(viewer_key).update(updater)

    def clear_search_history(self, viewer_key: str) -> dict[str, Any]:
        now = utcnow().isoformat(timespec="seconds")
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            current = {**empty_state(), **(state if isinstance(state, dict) else {})}
            current["search_history"] = []
            current["search_history_updated_at"] = now
            current["events"] = [e for e in current.get("events", []) if isinstance(e,dict)
                                 and e.get("action") not in {"search","search_intent"}]
            current["feed_snapshots"] = {}
            return current
        return self._store(viewer_key).update(updater)

    def pause(self, viewer_key: str, paused: bool) -> dict[str, Any]:
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            previous = bool(state.get("personalization_paused"))
            state["personalization_paused"] = bool(paused)
            stamp = utcnow().isoformat(timespec="seconds")
            if previous != bool(paused):
                state["feed_snapshots"] = {}
                if previous:
                    state["timing_resume_at"] = stamp
            state["updated_at"] = stamp
            return state
        return self._store(viewer_key).update(updater)

    def set_reaction(self, viewer_key: str, article_id: str, reaction: str, detail: dict[str, Any]) -> dict[str, Any]:
        """Upsert the viewer's current reaction so toggles do not double-train."""

        normalized = str(reaction or "neutral").strip().lower()
        now = utcnow().isoformat(timespec="seconds")
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            reactions = state.get("reaction_events") if isinstance(state.get("reaction_events"), dict) else {}
            if normalized == "neutral":
                reactions.pop(str(article_id), None)
            else:
                reactions[str(article_id)] = {
                    "reaction": normalized,
                    "updated_at": now,
                    "detail": dict(detail or {}),
                    "personalization_eligible": not bool(state.get("personalization_paused")),
                }
            state["reaction_events"] = dict(list(reactions.items())[-2000:])
            state["updated_at"] = now
            return state
        return self._store(viewer_key).update(updater)

    def confirm_migration(self, viewer_key: str, legacy_key: str) -> dict[str, Any]:
        now = utcnow().isoformat(timespec="seconds")
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            state["migration"] = {
                "migrated_from_legacy_key": str(legacy_key),
                "confirmed_at": now,
                "legacy_source_preserved": True,
            }
            return state
        return self._store(viewer_key).update(updater)

    def reset(self, viewer_key: str) -> int:
        previous = self.read(viewer_key)
        count = len(previous.get("events") or [])
        self._store(viewer_key).write(empty_state())
        return count

    def append_events(
        self,
        viewer_key: str,
        events: list[dict[str, Any]],
        *,
        authorized_article_ids: set[str] | None = None,
        accepted_events: list[dict[str, Any]] | None = None,
    ) -> tuple[int, int, int]:
        accepted = 0
        duplicates = 0
        rejected = 0
        cutoff = utcnow() - dt.timedelta(days=self.window_days)
        newly_accepted = []
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            nonlocal accepted, duplicates, rejected
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            existing = state.get("events") if isinstance(state.get("events"), list) else []
            retained = []
            ids = set()
            qualified_impressions = set()
            for event in existing:
                try:
                    occurred = dt.datetime.fromisoformat(str(event.get("occurred_at") or "").replace("Z", "+00:00"))
                    if occurred.tzinfo is None:
                        occurred = occurred.replace(tzinfo=dt.timezone.utc)
                except (TypeError, ValueError):
                    continue
                if occurred >= cutoff:
                    retained.append(event)
                    ids.add(str(event.get("event_id") or ""))
                    if event.get("action") == "qualified_impression":
                        qualified_impressions.add((
                            str(event.get("feed_request_id") or ""),
                            str(event.get("article_id") or ""),
                        ))
            for event in events:
                event_id = str(event.get("event_id") or "")
                action = str(event.get("action") or "")
                if not event_id or action not in ALLOWED_EVENTS:
                    rejected += 1
                    continue
                if event_id in ids:
                    duplicates += 1
                    continue
                impression_key = (
                    str(event.get("feed_request_id") or ""),
                    str(event.get("article_id") or ""),
                )
                if action == "qualified_impression" and impression_key in qualified_impressions:
                    duplicates += 1
                    continue
                # Private search history check: if remember is off, drop search-derived events
                if action in {"search_intent", "search"}:
                    prefs = state.get("preferences") if isinstance(state.get("preferences"), dict) else {}
                    if not bool(prefs.get("remember_search_history", True)):
                        rejected += 1
                        continue
                    # normalize query, length-limit
                    detail = event.get("detail") if isinstance(event.get("detail"), dict) else {}
                    q = " ".join(str(detail.get("query") or "").split())[:120]
                    if len(q) < 2:
                        q = " ".join(str(event.get("query") or "").split())[:120]
                    lower = q.casefold() if q else ""
                    # deduplicate rapid repeats within 60s, bound per query
                    now_dt = None
                    try:
                        now_dt = dt.datetime.fromisoformat(str(event.get("occurred_at") or "").replace("Z", "+00:00"))
                        if now_dt.tzinfo is None:
                            now_dt = now_dt.replace(tzinfo=dt.timezone.utc)
                    except Exception:
                        now_dt = utcnow()
                    # count existing search events for same query and check recent
                    recent_same = 0
                    for existing in retained:
                        if str(existing.get("action") or "") not in {"search_intent", "search"}:
                            continue
                        ed = existing.get("detail") if isinstance(existing.get("detail"), dict) else {}
                        eq = " ".join(str(ed.get("query") or "").split())[:120].casefold()
                        if eq == lower and lower:
                            recent_same += 1
                            try:
                                occ = dt.datetime.fromisoformat(str(existing.get("occurred_at") or "").replace("Z", "+00:00"))
                                if occ.tzinfo is None:
                                    occ = occ.replace(tzinfo=dt.timezone.utc)
                                if abs((now_dt - occ).total_seconds()) < 60:
                                    # rapid repeat deduplicate
                                    raise StopIteration
                            except StopIteration:
                                duplicates += 1
                                # skip this event entirely
                                lower = None
                                break
                            except Exception:
                                pass
                    if lower is None:
                        continue
                    if recent_same >= 5:
                        rejected += 1
                        continue
                    # also bound total search events over time to prevent dominance
                    total_search = sum(1 for e in retained if str(e.get("action") or "") in {"search_intent", "search"})
                    if total_search >= 50:
                        # drop oldest search event to keep bounded, but still accept new
                        # remove oldest search to keep memory bounded
                        for idx, ev in enumerate(retained):
                            if str(ev.get("action") or "") in {"search_intent", "search"}:
                                retained.pop(idx)
                                break
                article_id = str(event.get("article_id") or "")
                authorized = authorized_article_ids or set()
                if action not in {"interest_edit", "feed_refresh", "search_intent", "search", "daily_briefing_open"} and (
                    not article_id
                    or (
                        article_id not in (state.get("served") or {})
                        and article_id not in authorized
                    )
                ):
                    rejected += 1
                    continue
                normalized = dict(event)
                normalized["occurred_at"] = str(event.get("occurred_at") or utcnow().isoformat(timespec="seconds"))
                normalized.pop("viewer_id", None)
                eligible = not bool(state.get("personalization_paused"))
                resumed = str(state.get("timing_resume_at") or "")
                if resumed:
                    try:
                        occurrence = dt.datetime.fromisoformat(normalized["occurred_at"].replace("Z","+00:00"))
                        if occurrence.tzinfo is None:
                            occurrence = occurrence.replace(tzinfo=dt.timezone.utc)
                        eligible = eligible and occurrence >= dt.datetime.fromisoformat(resumed)
                    except (ValueError,TypeError):
                        eligible = False
                normalized["personalization_eligible"] = eligible
                retained.append(normalized)
                newly_accepted.append(normalized)
                ids.add(event_id)
                if action == "qualified_impression":
                    qualified_impressions.add(impression_key)
                accepted += 1
            state["events"] = retained[-self.max_events:]
            state["updated_at"] = utcnow().isoformat(timespec="seconds")
            return state
        self._store(viewer_key).update(updater)
        if accepted_events is not None:
            accepted_events.extend(newly_accepted)
        return accepted, duplicates, rejected

    def mark_seen_external(
        self,
        viewer_key: str,
        article_ids: list[str],
        *,
        surface: str = "shared_briefing",
    ) -> None:
        """Remember a validated non-For-You view without changing visit time."""

        now = utcnow().isoformat(timespec="seconds")

        def updater(state: dict[str, Any]) -> dict[str, Any]:
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            served = state.get("served") if isinstance(state.get("served"), dict) else {}
            for article_id in article_ids:
                if article_id:
                    served[str(article_id)] = {
                        "at": now,
                        "feed_request_id": "",
                        "surface": str(surface or "shared_briefing"),
                    }
            state["served"] = dict(list(served.items())[-2000:])
            return state

        self._store(viewer_key).update(updater)

    def daily_visit_cutoff(self, viewer_key: str, day: str) -> str:
        """Keep a stable prior-visit cutoff throughout the current IST edition."""
        now = utcnow().isoformat(timespec="seconds")
        def updater(state):
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            current = state.get("daily_edition_anchor") or {}
            if current.get("day") != day:
                state["daily_edition_anchor"] = {"day": day, "prior_visit": state.get("last_visit_at") or "", "created_at": now}
            return state
        updated = self._store(viewer_key).update(updater)
        return str((updated.get("daily_edition_anchor") or {}).get("prior_visit") or "")

    def mark_served(self, viewer_key: str, article_ids: list[str], feed_request_id: str) -> None:
        now = utcnow().isoformat(timespec="seconds")
        def updater(state: dict[str, Any]) -> dict[str, Any]:
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            served = state.get("served") if isinstance(state.get("served"), dict) else {}
            for article_id in article_ids:
                if article_id:
                    served[str(article_id)] = {"at": now, "feed_request_id": feed_request_id}
            state["served"] = dict(list(served.items())[-2000:])
            previous_visit = state.get("last_visit_at") or ""
            state["previous_visit_at"] = previous_visit
            state["last_visit_at"] = now
            return state
        self._store(viewer_key).update(updater)

    def save_feed_snapshot(
        self,
        viewer_key: str,
        snapshot_id: str,
        article_ids: list[str],
        *,
        previous_visit_at: str = "",
        max_snapshots: int = 8,
        ttl_minutes: int = 1440,
        ranking_context: str = "",
    ) -> dict[str, Any]:
        """Persist a compact ranking order for stable load-more pagination.

        Only server-derived article identifiers and timestamps are stored. The
        article payload remains in the shared briefing, keeping the per-viewer
        JSON small and portable across application restarts.
        """

        now = utcnow()
        created_at = now.isoformat(timespec="seconds")
        cutoff = now - dt.timedelta(minutes=max(1, int(ttl_minutes)))
        normalized_ids = list(dict.fromkeys(
            str(article_id).strip()
            for article_id in article_ids
            if str(article_id).strip()
        ))

        def updater(state: dict[str, Any]) -> dict[str, Any]:
            state = {**empty_state(), **(state if isinstance(state, dict) else {})}
            stored = state.get("feed_snapshots") if isinstance(state.get("feed_snapshots"), dict) else {}
            retained: dict[str, dict[str, Any]] = {}
            for key, value in stored.items():
                if not isinstance(value, dict):
                    continue
                try:
                    created = dt.datetime.fromisoformat(str(value.get("created_at") or "").replace("Z", "+00:00"))
                    if created.tzinfo is None:
                        created = created.replace(tzinfo=dt.timezone.utc)
                except (TypeError, ValueError):
                    continue
                if created >= cutoff:
                    retained[str(key)] = value
            retained[str(snapshot_id)] = {
                "created_at": created_at,
                "article_ids": normalized_ids,
                "previous_visit_at": str(previous_visit_at or ""),
                "ranking_context": str(ranking_context or "")[:64],
            }
            state["feed_snapshots"] = dict(list(retained.items())[-max(1, int(max_snapshots)):])
            return state

        updated = self._store(viewer_key).update(updater)
        return dict((updated.get("feed_snapshots") or {}).get(str(snapshot_id)) or {})

    def read_feed_snapshot(
        self,
        viewer_key: str,
        snapshot_id: str,
        *,
        ttl_minutes: int = 1440,
    ) -> dict[str, Any] | None:
        snapshot = (self.read(viewer_key).get("feed_snapshots") or {}).get(str(snapshot_id))
        if not isinstance(snapshot, dict):
            return None
        try:
            created = dt.datetime.fromisoformat(str(snapshot.get("created_at") or "").replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=dt.timezone.utc)
        except (TypeError, ValueError):
            return None
        if created < utcnow() - dt.timedelta(minutes=max(1, int(ttl_minutes))):
            return None
        ids = snapshot.get("article_ids")
        if not isinstance(ids, list):
            return None
        return {
            "created_at": created.isoformat(timespec="seconds"),
            "article_ids": [str(value) for value in ids if str(value)],
            "previous_visit_at": str(snapshot.get("previous_visit_at") or ""),
            "ranking_context": str(snapshot.get("ranking_context") or ""),
        }
