"""FastAPI surface for private For You ranking and shared Briefing reads."""

from __future__ import annotations

import json
import os
import datetime as dt
import hashlib
import threading
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException, Query, Request, Response

from core.settings import NEWS_RUNTIME_DIR
from news_scrapper.discovery_hunt.service import record_best_effort as record_discovery_hunt
from news_scrapper.newsroom_visibility import general_news_items, is_regional_newsroom_only
from news_scrapper.samsung_internal_feed import all_news_hero_eligible
from .identity import clear_viewer_cookie, resolve_viewer
from .knox_identity import knox_enabled
from .candidates import article_id, collect_candidates
from .events import aggregate_quality_metrics
from .migration import legacy_migration_offer
from .preferences import ViewerRepository, taxonomy
from .schemas import PauseRequest, ReactionRequest, RecommendationEventBatch, ViewerPreferences
from .service import RecommendationService
from .scoring import article_outcomes, article_topics, source_family
from .following import build_following_threads
from .reactions import ReactionRepository


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


FOR_YOU_ENABLED = env_bool("FOR_YOU_ENABLED", True)
FOR_YOU_DEFAULT_LANDING = env_bool("FOR_YOU_DEFAULT_LANDING", True)
UNIFIED_CORPUS_ENABLED = env_bool("UNIFIED_CORPUS_ENABLED", True)
LEGACY_PROFILE_ROUTING_ENABLED = env_bool("LEGACY_PROFILE_ROUTING_ENABLED", False)
HOOKS_ENABLED = env_bool("FOR_YOU_HOOKS_ENABLED", True)
SEMANTIC_AFFINITY_ENABLED = env_bool("FOR_YOU_SEMANTIC_AFFINITY_ENABLED", False)
RANKING_V2_ENABLED = env_bool("FOR_YOU_RANKING_V2_ENABLED", True)
ADAPTIVE_ENABLED = RANKING_V2_ENABLED and env_bool("FOR_YOU_ADAPTIVE_ENABLED", False)
EXPLORATION_PERCENT = env_int("FOR_YOU_EXPLORATION_PERCENT", 15, 0, 50)
EVENT_BATCH_SIZE = env_int("FOR_YOU_EVENT_BATCH_SIZE", 10, 1, 100)
EVENT_FLUSH_SECONDS = env_int("FOR_YOU_EVENT_FLUSH_SECONDS", 15, 2, 120)
REACTION_CONSENSUS_MIN_VOTES = env_int("REACTION_CONSENSUS_MIN_VOTES", 5, 3, 1000)
try:
    REACTION_CONSENSUS_RATIO = max(0.51, min(1.0, float(os.environ.get("REACTION_CONSENSUS_RATIO", "0.70"))))
except (TypeError, ValueError):
    REACTION_CONSENSUS_RATIO = 0.70
BROADCAST_VISIBILITY_MODE = os.environ.get(
    "BROADCAST_VISIBILITY_MODE", "interest"
).strip().lower()
if BROADCAST_VISIBILITY_MODE not in {"interest", "restricted"}:
    BROADCAST_VISIBILITY_MODE = "interest"

REPOSITORY = ViewerRepository(NEWS_RUNTIME_DIR / "recommendation" / "viewers")
REACTIONS = ReactionRepository(NEWS_RUNTIME_DIR / "recommendation" / "reactions.json")
SERVICE = RecommendationService(
    REPOSITORY,
    exploration_percent=EXPLORATION_PERCENT,
    hooks_enabled=HOOKS_ENABLED,
    semantic_affinity_enabled=SEMANTIC_AFFINITY_ENABLED,
    ranking_v2=RANKING_V2_ENABLED,
    activity_store_provider=lambda: _legacy().ACTIVITY_STORE,
)
router = APIRouter(tags=["For You"])

print(
    "[FOR YOU] "
    f"enabled={FOR_YOU_ENABLED} default_landing={FOR_YOU_DEFAULT_LANDING} "
    f"hooks={HOOKS_ENABLED} semantic_affinity={SEMANTIC_AFFINITY_ENABLED} ranking_v2={RANKING_V2_ENABLED} adaptive={ADAPTIVE_ENABLED} "
    f"profile_mode={'unified' if UNIFIED_CORPUS_ENABLED else 'legacy'} "
    f"broadcast_visibility={BROADCAST_VISIBILITY_MODE}",
    flush=True,
)


def _legacy():
    from news_scrapper import application as legacy
    return legacy


def _briefing_snapshot(fn):
    from functools import wraps
    from contextlib import nullcontext
    @wraps(fn)
    def wrapped(*args, **kwargs):
        legacy = _legacy()
        scope = getattr(legacy, "briefing_read_scope", nullcontext)
        with scope():
            return fn(*args, **kwargs)
    return wrapped


@_briefing_snapshot
def _profile_and_articles(request: Request, hero_extra: list | None = None) -> tuple[str, list[dict]]:
    legacy = _legacy()
    profile = legacy.get_profile_for_request(request)
    serving_profile = legacy.DEFAULT_PROFILE if UNIFIED_CORPUS_ENABLED else profile
    latest = legacy.get_latest_briefing_file_for_profile(serving_profile)
    if UNIFIED_CORPUS_ENABLED:
        # Unified history is authoritative. The former shadow directory is no
        # longer a serving dependency and cannot silently lag the scheduler.
        latest = legacy.get_latest_briefing_file_for_profile(legacy.DEFAULT_PROFILE)
    if not latest:
        return profile, []
    try:
        if hasattr(legacy, "read_briefing_payload"):
            payload = legacy.read_briefing_payload(latest)
        else:
            with open(latest, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return profile, []
    payload = payload if isinstance(payload, list) else []
    articles = general_news_items(payload)
    def visible_records(records):
        if UNIFIED_CORPUS_ENABLED:
            visible = legacy.filter_viewer_hidden(records, request, "default")
            visible = legacy.filter_viewer_hidden(visible, request, "broadcast")
            return legacy.apply_learned_regions(visible, legacy.DEFAULT_PROFILE)
        visible = legacy.filter_viewer_hidden(records, request, profile)
        return legacy.apply_learned_regions(visible, profile)
    visible = visible_records(articles)
    if hero_extra is not None:
        visible = [dict(item, all_news_hero_eligible=all_news_hero_eligible(item)) for item in visible]
        # Regional clusters remain absent from ordinary All News.
        hero_extra.extend(visible_records([
            item for item in payload if is_regional_newsroom_only(item)
            and all_news_hero_eligible(item)
        ]))
    return ("unified" if UNIFIED_CORPUS_ENABLED else profile), visible


def _resolve(request: Request, response: Response) -> tuple[str, bool, str]:
    key, created = resolve_viewer(request, response)
    profile = _legacy().get_profile_for_request(request)
    return key, created, profile


# Engagement-eligible pool: briefing + retained history + published internal contributions
# Bounded cache with invalidation when retained files or published content changes
_ENGAGEMENT_RAW_CACHE: list[dict] | None = None
_ENGAGEMENT_RAW_SIGNATURE: tuple | None = None
_ENGAGEMENT_RAW_LOCK = threading.RLock()


def _engagement_pool_signature() -> tuple:
    legacy = _legacy()
    try:
        # History files signature
        if UNIFIED_CORPUS_ENABLED:
            history_files = legacy.get_profile_history_files(legacy.DEFAULT_PROFILE)
        else:
            # legacy profile routing: collect for current? Use unified as fallback for engagement
            history_files = legacy.get_profile_history_files(legacy.DEFAULT_PROFILE)
        if getattr(legacy, "INTELLIGENCE_SQLITE_AUTHORITATIVE", False):
            history_files = [p for p in history_files if Path(p).name.startswith("briefing_")]
            history_sig = tuple(sorted(legacy.briefing_signatures(history_files).items()))
        else:
            history_sig = []
            for path in sorted(history_files):
                try:
                    p = Path(path)
                    stat = p.stat()
                    history_sig.append((str(p.resolve()), stat.st_mtime_ns, stat.st_size))
                except OSError:
                    history_sig.append((str(path), 0, 0))
            history_sig = tuple(history_sig)
    except Exception:
        history_sig = ()
    # Published internal contributions signature – use file metadata only, avoid parsing store for cache hit
    try:
        from news_scrapper.internal_content import storage as _internal_storage
        pub_path = Path(_internal_storage.CONTRIBUTIONS_FILE)
        try:
            stat = pub_path.stat()
            pub_sig = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            pub_sig = (0, 0)
    except Exception:
        pub_sig = (0, 0)
    return (history_sig, pub_sig)


@_briefing_snapshot
def _load_raw_engagement_pool() -> list[dict]:
    global _ENGAGEMENT_RAW_CACHE, _ENGAGEMENT_RAW_SIGNATURE
    sig = _engagement_pool_signature()
    with _ENGAGEMENT_RAW_LOCK:
        if _ENGAGEMENT_RAW_CACHE is not None and _ENGAGEMENT_RAW_SIGNATURE == sig:
            return _ENGAGEMENT_RAW_CACHE
    # Build pool outside lock to avoid blocking, then store under lock if still current
    legacy = _legacy()
    raw_pool: list[dict] = []
    # 1. Retained briefing history (includes latest) – sorted newest first, prefer newest on duplicate
    try:
        if UNIFIED_CORPUS_ENABLED:
            history_files = legacy.get_profile_history_files(legacy.DEFAULT_PROFILE)
        else:
            history_files = legacy.get_profile_history_files(legacy.DEFAULT_PROFILE)
        # Sort newest first by mtime (fallback to filename)
        def _file_sort_key(p):
            try:
                return Path(p).stat().st_mtime_ns
            except OSError:
                return 0
        if getattr(legacy, "INTELLIGENCE_SQLITE_AUTHORITATIVE", False):
            history_files = [p for p in history_files if Path(p).name.startswith("briefing_")]
            signatures = legacy.briefing_signatures(history_files)
            history_files = sorted(history_files, key=lambda p: signatures[p][0], reverse=True)
        else:
            history_files = sorted(history_files, key=_file_sort_key, reverse=True)
        for path in history_files:
            try:
                if hasattr(legacy, "read_briefing_payload"):
                    payload = legacy.read_briefing_payload(path)
                else:
                    with open(path, "r", encoding="utf-8") as handle:
                        payload = json.load(handle)
                if not isinstance(payload, list):
                    continue
                for raw in payload:
                    if isinstance(raw, dict) and str(raw.get("title") or "").strip():
                        copied = dict(raw)
                        raw_pool.append(copied)
            except (OSError, json.JSONDecodeError):
                continue
    except Exception:
        pass
    # 2. Published internal contributions (Samsung News)
    try:
        from news_scrapper.internal_content import service as _internal_service
        published = _internal_service.list_published()
        for rec in published:
            if not isinstance(rec, dict):
                continue
            title = str(rec.get("title") or "").strip()
            if not title:
                continue
            # Convert to article-like dict for engagement
            article = {
                "title": title,
                "summary": str(rec.get("summary") or rec.get("body") or "")[:2000],
                "master_summary": str(rec.get("summary") or rec.get("body") or "")[:2000],
                "snippet": str(rec.get("summary") or "")[:2000],
                "source": str(rec.get("author") or rec.get("owner_name") or "Samsung Internal"),
                "src": str(rec.get("author") or rec.get("owner_name") or "Samsung Internal"),
                "category": str(rec.get("category") or "Internal"),
                "region": "Global",
                "vertical": "technology",
                "audiences": ["all"],
                "source_count": 1,
                "importance_score": 80,
                "is_published_internal": True,
                "published_id": str(rec.get("id") or ""),
                "id": str(rec.get("id") or ""),
                "canonical_link": f"internal://{rec.get('id')}",
                "link": f"internal://{rec.get('id')}",
                "url": f"internal://{rec.get('id')}",
                # preserve original record for debugging
                "_published_record": rec,
            }
            raw_pool.append(article)
    except Exception:
        pass
    # Deduplicate by article_id to avoid uncontrolled growth, keep first occurrence
    # Use article_id to dedup, but preserve order: history first, then published
    deduped: dict[str, dict] = {}
    for art in raw_pool:
        key = article_id(art)
        if not key:
            continue
        if key not in deduped:
            deduped[key] = art
    result = list(deduped.values())
    with _ENGAGEMENT_RAW_LOCK:
        # Re-check signature before committing to avoid race
        current_sig = _engagement_pool_signature()
        if current_sig == sig:
            _ENGAGEMENT_RAW_CACHE = result
            _ENGAGEMENT_RAW_SIGNATURE = sig
    return result


@_briefing_snapshot
def _engagement_candidates_for_request(request: Request) -> list[dict]:
    raw_pool = _load_raw_engagement_pool()
    legacy = _legacy()
    # For test compatibility and to ensure patched _profile_and_articles is honored, merge its articles
    try:
        _, profile_articles = _profile_and_articles(request)
        # Add any profile articles not already in raw pool (deduplicate later via collect_candidates)
        if profile_articles:
            raw_pool = raw_pool + profile_articles
    except Exception:
        pass
    # Split into history/briefing vs published for hidden handling
    history_like = [a for a in raw_pool if not a.get("is_published_internal")]
    published_like = [a for a in raw_pool if a.get("is_published_internal")]
    # Apply hidden filtering to history/briefing articles per viewer, preserve published
    try:
        if UNIFIED_CORPUS_ENABLED:
            visible_history = legacy.filter_viewer_hidden(history_like, request, "default")
            visible_history = legacy.filter_viewer_hidden(visible_history, request, "broadcast")
            # Apply learned regions to history as well for consistency
            visible_history = legacy.apply_learned_regions(visible_history, legacy.DEFAULT_PROFILE)
        else:
            profile = legacy.get_profile_for_request(request)
            visible_history = legacy.filter_viewer_hidden(history_like, request, profile)
            visible_history = legacy.apply_learned_regions(visible_history, profile)
    except Exception:
        visible_history = history_like
    merged = visible_history + published_like
    # Retain every distinct article_id; do NOT apply cluster deduplication (feed diversity) to engagement validation
    entitled = {"all", "technology", "default", "broadcast"}
    candidates: list[dict] = []
    seen_ids: set[str] = set()
    for raw in merged:
        if not isinstance(raw, dict) or not str(raw.get("title") or "").strip():
            continue
        if raw.get("removed") or raw.get("globally_removed"):
            continue
        audiences = raw.get("audiences") or raw.get("audience") or ["all"]
        if isinstance(audiences, str):
            audiences = [audiences]
        norm_aud = {str(v).strip().casefold() for v in audiences if str(v).strip()}
        if "all" not in norm_aud and not (norm_aud & entitled):
            continue
        # Deduplicate by canonical article identity only, keep first (newest due to sorted raw_pool)
        aid = article_id(raw)
        if not aid or aid in seen_ids:
            continue
        seen_ids.add(aid)
        c = dict(raw)
        c["article_id"] = aid
        c["cluster_id"] = c.get("cluster_id") or aid
        candidates.append(c)
    return candidates


SHARED_EVENT_ACTIONS = {
    "dossier_open",
    "dossier_dwell",
    "source_open",
    "why_this_story_open",
    "save",
    "unsave",
    "select",
    "approve",
    "interested",
    "not_interested",
    "less_like_this",
    "hide",
}
TRACK_ACTION_MAP = {
    "dossier_open": "dossier_open",
    "dossier_dwell": "dossier_dwell",
    "source_open": "source_open",
    "why_this_story_open": "why_this_story_open",
    "save_for_later": "save",
    "save_for_later_remove": "unsave",
    "select": "select",
    "archive_import": "select",
    "approve": "approve",
    "vote_interested": "interested",
    "vote_not_interested": "not_interested",
    "hide_personal": "hide",
}


def _article_aliases(item: dict) -> set[str]:
    aliases = {article_id(item)}
    for key in ("article_id", "id", "canonical_link", "link", "url", "_publishedId", "published_id", "internal_id"):
        value = str(item.get(key) or "").strip()
        if value:
            aliases.add(value.casefold())
        if key == "id" and isinstance(item.get("_published_record"), dict):
            nested = str(item["_published_record"].get("id") or "").strip()
            if nested:
                aliases.add(nested.casefold())
    return aliases

def _title_alias(item: dict) -> str:
    t = str(item.get("title") or "").strip()
    return t.casefold() if t else ""

def _resolve_shared_article(request: Request, detail: dict) -> dict | None:
    candidates = _engagement_candidates_for_request(request)
    # Prefer exact canonical identifiers; title fallback only when unambiguous and no explicit exact was provided
    exact_requested: set[str] = set()
    has_explicit_exact = False
    for key in ("article_id", "id", "canonical_link", "link", "url", "_publishedId", "published_id", "internal_id"):
        v = str(detail.get(key) or "").strip()
        if v:
            exact_requested.add(v.casefold())
            has_explicit_exact = True
    # Exact match via explicit identifiers or article_id hash (if detail had any explicit, the hash is also considered)
    # Only add article_id hash if detail had at least one explicit exact identifier, to avoid title-hash polluting
    if has_explicit_exact:
        rid = article_id(detail)
        if rid:
            exact_requested.add(rid.casefold())
        for candidate in candidates:
            if exact_requested & _article_aliases(candidate):
                return candidate
        # Explicit exact was provided but didn't match – do not silently fallback to title
        return None
    # No explicit exact – try exact via article_id hash? For title-only detail, article_id hash is title hash, but candidate may be hash of link
    # So we should not rely on hash; instead try title fallback directly
    # Also try exact via article_id hash as fallback if it matches (covers case where both use same hashing)
    rid = article_id(detail)
    if rid:
        for candidate in candidates:
            if rid.casefold() == article_id(candidate).casefold():
                return candidate
    # Title fallback – only when unambiguous
    detail_title = _title_alias(detail)
    if not detail_title:
        return None
    title_matches = [c for c in candidates if _title_alias(c) == detail_title]
    if len(title_matches) == 1:
        return title_matches[0]
    return None


def _validated_shared_event(
    request: Request,
    *,
    action: str,
    detail: dict,
    event_id: str = "",
    occurred_at: str = "",
    active_ms: int = 0,
    visible_ratio: float = 0.0,
    surface: str = "shared_briefing",
) -> tuple[dict, str] | None:
    normalized_action = str(action or "").strip().lower()
    if normalized_action not in SHARED_EVENT_ACTIONS:
        return None
    active_ms = max(0, min(86_400_000, int(active_ms or 0)))
    # An accidental open must not train interest. The audit trail remains in
    # usage_tracker.json, but recommender ingestion begins at five seconds.
    if normalized_action == "dossier_dwell" and active_ms < 5_000:
        return None
    article = _resolve_shared_article(request, detail)
    if article is None:
        return None
    identifier = article_id(article)
    occurred = str(occurred_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    supplied_event_id = str(event_id or "").strip()
    if len(supplied_event_id) < 8:
        supplied_event_id = hashlib.sha256(
            f"{normalized_action}|{identifier}|{occurred}".encode("utf-8")
        ).hexdigest()[:32]
    safe_detail = {
        "title": str(article.get("title") or "")[:500],
        "source": str(article.get("source") or article.get("src") or "")[:300],
        "topics": article_topics(article),
        "outcomes": article_outcomes(article),
        "source_family": source_family(article),
        "vertical": str(article.get("vertical") or "technology")[:80],
    }
    return ({
        "event_id": supplied_event_id[:160],
        "action": normalized_action,
        "article_id": identifier,
        "cluster_id": str(article.get("cluster_id") or "")[:300],
        "surface": str(surface or "shared_briefing")[:80],
        "position": None,
        "occurred_at": occurred[:80],
        "active_ms": active_ms,
        "visible_ratio": max(0.0, min(1.0, float(visible_ratio or 0.0))),
        "detail": safe_detail,
    }, identifier)


def record_shared_briefing_event(
    request: Request,
    response: Response,
    *,
    track_action: str,
    detail: dict,
    event_id: str = "",
    occurred_at: str = "",
    active_ms: int = 0,
    visible_ratio: float = 0.0,
) -> dict:
    """Bridge validated shared-Briefing behavior into For You state."""

    action = TRACK_ACTION_MAP.get(str(track_action or "").strip().lower())
    if not action:
        return {"accepted": 0, "duplicates": 0, "rejected": 0, "ignored": True}
    validated = _validated_shared_event(
        request,
        action=action,
        detail=detail if isinstance(detail, dict) else {},
        event_id=event_id,
        occurred_at=occurred_at,
        active_ms=active_ms,
        visible_ratio=visible_ratio,
    )
    if validated is None:
        return {"accepted": 0, "duplicates": 0, "rejected": 1, "ignored": True}
    event, identifier = validated
    key, _ = resolve_viewer(request, response)
    accepted, duplicates, rejected = REPOSITORY.append_events(
        key,
        [event],
        authorized_article_ids={identifier},
    )
    if accepted:
        REPOSITORY.mark_seen_external(key, [identifier], surface="shared_briefing")
    return {
        "accepted": accepted,
        "duplicates": duplicates,
        "rejected": rejected,
        "ignored": False,
        "article_id": identifier,
    }


@router.get("/viewer/recommendation-status")
def recommendation_status(request: Request, response: Response):
    key, created, profile = _resolve(request, response)
    legacy = _legacy()
    state = REPOSITORY.read(key)
    legacy_profile = legacy.get_signed_migration_source(request)
    return {
        "status": "success",
        "enabled": FOR_YOU_ENABLED,
        "default_landing": FOR_YOU_DEFAULT_LANDING,
        "adaptive_enabled": ADAPTIVE_ENABLED,
        "hooks_enabled": HOOKS_ENABLED,
        "semantic_affinity_enabled": SEMANTIC_AFFINITY_ENABLED,
        "event_batch_size": EVENT_BATCH_SIZE,
        "event_flush_seconds": EVENT_FLUSH_SECONDS,
        "exploration_percent": EXPLORATION_PERCENT,
        "broadcast_visibility_mode": BROADCAST_VISIBILITY_MODE,
        "profile_mode": "unified" if UNIFIED_CORPUS_ENABLED else "legacy",
        "legacy_profile_routing": LEGACY_PROFILE_ROUTING_ENABLED,
        "active_profile": profile,
        "identity_created": created,
        "mode": (
            "paused" if state.get("personalization_paused")
            else "configured" if (state.get("preferences") or {}).get("completed_at")
            else "starter"
        ),
        "migration_offer": legacy_migration_offer(state, legacy_profile),
        "taxonomy": taxonomy(),
    }


@router.get("/viewer/preferences")
def read_preferences(request: Request, response: Response):
    key, _, _ = _resolve(request, response)
    state = REPOSITORY.read(key)
    return {
        "status": "success",
        "preferences": state.get("preferences"),
        "personalization_paused": bool(state.get("personalization_paused")),
        "taxonomy": taxonomy(),
    }


@router.put("/viewer/preferences")
def update_preferences(payload: ViewerPreferences, request: Request, response: Response):
    key, _, _ = _resolve(request, response)
    if hasattr(payload, "model_dump"):
        try:
            data = payload.model_dump(exclude_unset=True)
        except TypeError:
            data = payload.model_dump()
    else:
        data = payload.dict(exclude_unset=True)
    state = REPOSITORY.update_preferences(key, data)
    return {"status": "success", "preferences": state.get("preferences")}


@router.post("/viewer/preferences/complete")
def complete_preferences(payload: ViewerPreferences, request: Request, response: Response):
    key, _, _ = _resolve(request, response)
    if hasattr(payload, "model_dump"):
        try:
            data = payload.model_dump(exclude_unset=True)
        except TypeError:
            data = payload.model_dump()
    else:
        data = payload.dict(exclude_unset=True)
    state = REPOSITORY.update_preferences(key, data, complete=True)
    record_discovery_hunt(request, "preferences_saved")
    return {"status": "success", "preferences": state.get("preferences"), "mode": "configured"}


@router.post("/viewer/preferences/onboarding")
def complete_adaptive_onboarding(request: Request, response: Response, payload: dict = Body(default={})):
    if not ADAPTIVE_ENABLED or not FOR_YOU_ENABLED:
        raise HTTPException(status_code=404, detail="Adaptive personalization is not enabled.")
    key, _, profile = _resolve(request, response)
    from .adaptive import onboarding_profile, research_candidates, unified_candidates
    worlds, ids = payload.get("worlds", []), payload.get("story_ids", [])
    if not isinstance(worlds, list) or not isinstance(ids, list) or len(worlds) > 9 or len(ids) > 12:
        raise HTTPException(status_code=422, detail="Invalid onboarding selection.")
    _, news = _profile_and_articles(request)
    candidates = collect_candidates(unified_candidates(news, research_candidates()), entitled_audiences={"all", "technology", "default", "broadcast"})
    try:
        data = onboarding_profile(worlds, ids, candidates)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    state = REPOSITORY.update_preferences(key, data, complete=True)
    record_discovery_hunt(request, "preferences_saved")
    try:
        _legacy().ACTIVITY_STORE.record(browser_key=key, device_id="", action="adaptive_onboarding_complete", profile=profile, detail={"surface": "for_you"})
    except Exception:
        pass
    return {"status": "success", "preferences": state.get("preferences")}


@router.post("/viewer/research-interest")
def record_research_interest(request: Request, response: Response, payload: dict = Body(default={})):
    if not ADAPTIVE_ENABLED or not FOR_YOU_ENABLED:
        raise HTTPException(status_code=404, detail="Adaptive personalization is not enabled.")
    key, _, _ = _resolve(request, response)
    from .adaptive import research_candidates
    kind = str(payload.get("kind") or "")
    ident = str(payload.get("id") or "")
    event_id = str(payload.get("event_id") or "")[:160]
    if not event_id or len(ident) > 300:
        raise HTTPException(status_code=422, detail="Invalid research interaction.")
    candidate = next((x for x in research_candidates() if x["content_type"] == kind and x["artifact_id"] == ident), None)
    if not candidate:
        return {"status": "ignored"}
    aid = article_id(candidate)
    event = {"event_id": event_id, "article_id": aid, "action": "research_open",
             "occurred_at": dt.datetime.now(dt.timezone.utc).isoformat(), "surface": "research",
             "detail": {"title": candidate["title"], "topics": article_topics(candidate),
                        "outcomes": article_outcomes(candidate), "source_family": "research"}}
    accepted, _, _ = REPOSITORY.append_events(key, [event], authorized_article_ids={aid})
    return {"status": "success", "accepted": accepted}


@router.post("/viewer/preferences/migrate")
def confirm_legacy_migration(request: Request, response: Response, confirmed: bool = Body(True, embed=True)):
    key, _, _ = _resolve(request, response)
    legacy = _legacy()
    client_ip = legacy.get_client_ip(request)
    legacy_key = legacy.get_viewer_key(client_ip)
    legacy_profile = legacy.get_signed_migration_source(request)
    if not confirmed:
        return {"status": "success", "migrated": False}
    if not str(legacy_profile.get("display_name") or "").strip():
        raise HTTPException(status_code=404, detail="No legacy desk was found for this browser to continue.")
    state = REPOSITORY.confirm_migration(key, legacy_key)
    return {
        "status": "success",
        "migrated": True,
        "display_name": legacy_profile.get("display_name"),
        "legacy_source_preserved": bool((state.get("migration") or {}).get("legacy_source_preserved")),
    }


@router.post("/viewer/preferences/pause")
def pause_preferences(payload: PauseRequest, request: Request, response: Response):
    key, _, _ = _resolve(request, response)
    state = REPOSITORY.pause(key, payload.paused)
    return {"status": "success", "personalization_paused": state.get("personalization_paused")}


@router.post("/viewer/preferences/reset")
def reset_preferences(request: Request, response: Response):
    key, _, _ = _resolve(request, response)
    removed = REPOSITORY.reset(key)
    if not knox_enabled():
        clear_viewer_cookie(response)
    return {"status": "success", "removed_events": removed, "new_identity_on_next_request": not knox_enabled()}


@router.post("/viewer/recommendation-events")
def recommendation_events(payload: RecommendationEventBatch, request: Request, response: Response):
    key, _, profile = _resolve(request, response)
    values = []
    authorized_article_ids: set[str] = set()
    # Resolve visible server article metadata once per batch, rather than
    # trusting the client's topic/title labels or scanning history per event.
    v2_articles = None
    v2_hidden_articles = None
    for event in payload.events:
        value = event.model_dump() if hasattr(event, "model_dump") else event.dict()
        value["feed_request_id"] = payload.feed_request_id
        if str(value.get("surface") or "for_you") != "for_you":
            validated = _validated_shared_event(
                request,
                action=value.get("action"),
                detail=value.get("detail") if isinstance(value.get("detail"), dict) else {},
                event_id=value.get("event_id"),
                occurred_at=value.get("occurred_at"),
                active_ms=value.get("active_ms") or 0,
                visible_ratio=value.get("visible_ratio") or 0.0,
                surface=value.get("surface") or "shared_briefing",
            )
            if validated is None:
                # Keep an invalid placeholder so repository accounting returns
                # a rejection instead of silently claiming success.
                value["article_id"] = ""
            else:
                value, identifier = validated
                value["feed_request_id"] = payload.feed_request_id
                authorized_article_ids.add(identifier)
        elif RANKING_V2_ENABLED:
            action = str(value.get("action") or "")
            if action in {"search","search_intent"}:
                # Search intent originates only from the authoritative search API.
                value["action"] = ""
            elif action not in {"interest_edit","feed_refresh","daily_briefing_open"}:
                if v2_articles is None:
                    v2_articles = {article_id(a):a for a in _engagement_candidates_for_request(request)}
                identifier = str(value.get("article_id") or "")
                article = v2_articles.get(identifier)
                if article is None and action == "hide":
                    # The browser sends hide telemetry after the hide endpoint.
                    # Only recover metadata for a story actually hidden by
                    # this viewer and previously served to this viewer.
                    if v2_hidden_articles is None:
                        from .interest_model import stable_content_key
                        hidden = _legacy().get_viewer_hidden_items(request, profile)
                        if UNIFIED_CORPUS_ENABLED:
                            hidden = [*_legacy().get_viewer_hidden_items(request,"default"),
                                      *_legacy().get_viewer_hidden_items(request,"broadcast")]
                        hidden_keys = {stable_content_key(h) for h in hidden if isinstance(h,dict)}
                        served_ids = set(REPOSITORY.read(key).get("served") or {})
                        v2_hidden_articles = {}
                        for raw in _load_raw_engagement_pool():
                            aid = article_id(raw)
                            if aid in served_ids and stable_content_key(raw) in hidden_keys:
                                v2_hidden_articles[aid] = raw
                    article = v2_hidden_articles.get(identifier)
                if article is not None:
                    value["detail"] = {"title":str(article.get("title") or "")[:500],
                        "topics":article_topics(article),"outcomes":article_outcomes(article),
                        "source_family":source_family(article),
                        "section": str((value.get("detail") or {}).get("section") or "")[:40]}
                    if action == "dossier_dwell" and value.get("active_ms",0)<5000:
                        value["action"] = ""
                else:
                    # Keep the client event count if a served hidden story
                    # fell out of history, but never accept its supplied tags.
                    value["detail"] = {}
                    # The repository still requires a previously served ID.
                    # Preserve valid delayed engagement telemetry for older pages.
                    if action == "dossier_dwell" and value.get("active_ms",0)<5000:
                        value["action"] = ""
        values.append(value)
    accepted_events = []
    accepted, duplicates, rejected = REPOSITORY.append_events(
        key,
        values,
        authorized_article_ids=authorized_article_ids,
        accepted_events=accepted_events,
    )
    try:
        _legacy().ACTIVITY_STORE.record_browser_batch(
            key, profile, [event for event in accepted_events
                           if (event.get("surface") or "for_you") == "for_you"])
    except Exception as error:
        print(f"[ANALYTICS] Recommendation activity write failed: {type(error).__name__}", flush=True)
    if authorized_article_ids and accepted:
        REPOSITORY.mark_seen_external(
            key,
            sorted(authorized_article_ids),
            surface="shared_briefing",
        )
    return {
        "status": "success",
        "accepted": accepted,
        "duplicates": duplicates,
        "rejected": rejected,
    }


@router.get("/viewer/reactions")
def read_reactions(request: Request, response: Response, article_id: list[str] = Query(default=[])):
    key, _, _ = _resolve(request, response)
    return {"status": "success", "reactions": _reaction_snapshots(key, article_id[:100])}


def _reaction_snapshots(viewer_key: str, values: list[object]) -> dict[str, dict]:
    """Resolve either canonical reaction ids or stable article references.

    Shared Briefing records predate the recommendation service and do not all
    carry ``article_id`` yet.  Returning each snapshot under both the supplied
    reference and its canonical id keeps every rendering surface on one global
    count without asking the browser to reproduce the server's hash function.
    """
    aliases: list[tuple[str, str]] = []
    for value in values:
        supplied = str(value or "").strip()[:2000]
        if not supplied:
            continue
        lowered = supplied.casefold()
        canonical = lowered if len(lowered) == 24 and all(char in "0123456789abcdef" for char in lowered) else article_id({"article_key": supplied})
        if canonical:
            aliases.append((supplied, canonical))
    canonical_snapshots = REACTIONS.snapshots(viewer_key, list(dict.fromkeys(canonical for _, canonical in aliases)))
    result: dict[str, dict] = {}
    for supplied, canonical in aliases:
        snapshot = canonical_snapshots.get(canonical, {"like_count": 0, "dislike_count": 0, "viewer_reaction": "neutral"})
        result[supplied] = snapshot
        result[canonical] = snapshot
    return result


@router.post("/viewer/reactions/query")
def query_reactions(request: Request, response: Response, payload: dict = Body(default={})):
    key, _, _ = _resolve(request, response)
    values = payload.get("article_ids") if isinstance(payload, dict) else []
    values = values if isinstance(values, list) else []
    return {"status": "success", "reactions": _reaction_snapshots(key, values[:500])}


@router.put("/viewer/reactions")
def update_reaction(payload: ReactionRequest, request: Request, response: Response):
    key, _, _ = _resolve(request, response)
    supplied = payload.article if isinstance(payload.article, dict) else {}
    article = _resolve_shared_article(request, supplied)
    if article is None:
        raise HTTPException(status_code=404, detail="This article is no longer available in the shared briefing.")
    identifier = article_id(article)
    article["article_id"] = identifier
    detail = {
        "title": str(article.get("title") or "")[:500],
        "source": str(article.get("source") or article.get("src") or "")[:300],
        "topics": article_topics(article),
        "outcomes": article_outcomes(article),
        "source_family": source_family(article),
    }
    try:
        snapshot = REACTIONS.set(key, article, payload.reaction)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    REPOSITORY.set_reaction(key, identifier, payload.reaction, detail)
    if snapshot.get("changed"):
        if snapshot.get("viewer_reaction") == "like":
            record_discovery_hunt(request, "story_liked", article_key=identifier)
        try:
            action = {"like": "like", "dislike": "dislike", "neutral": "reaction_clear"}[
                snapshot["viewer_reaction"]]
            _legacy().record_browser_activity_best_effort(
                request, action, {"article_id": identifier, "title": detail["title"]})
        except Exception as error:
            print(f"[ANALYTICS] Reaction activity write failed: {type(error).__name__}", flush=True)
    return {"status": "success", "article_id": identifier, **snapshot, "scope": "one_vote_per_viewer"}


@router.get("/viewer/following")
def following_threads(request: Request, response: Response):
    _resolve(request, response)
    profile, articles = _profile_and_articles(request)
    legacy = _legacy()
    saved = legacy.get_viewer_saved_items(request, profile)
    if UNIFIED_CORPUS_ENABLED:
        saved = [
            *legacy.get_viewer_saved_items(request, "default"),
            *legacy.get_viewer_saved_items(request, "broadcast"),
        ]
    threads = build_following_threads(general_news_items(saved), articles)
    return {"status": "success", "threads": threads, "count": len(threads), "scope": "current_viewer_only"}


def _validated_timezone(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "UTC"
    try:
        import zoneinfo
        zoneinfo.ZoneInfo(raw)
        return raw
    except Exception:
        return "UTC"


def _activity_summary_for_viewer(viewer_key: str, tz_name: str) -> dict:
    import zoneinfo
    try:
        tz = zoneinfo.ZoneInfo(tz_name)
    except Exception:
        tz = zoneinfo.ZoneInfo("UTC")
        tz_name = "UTC"
    state = REPOSITORY.read(viewer_key)
    events = state.get("events") if isinstance(state.get("events"), list) else []
    reaction_events = state.get("reaction_events") if isinstance(state.get("reaction_events"), dict) else {}
    # Use supplied tz for reporting windows, store is UTC
    now_utc = dt.datetime.now(dt.timezone.utc)
    now_tz = now_utc.astimezone(tz)
    today_start = now_tz.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - dt.timedelta(days=1)
    # Monday is 0
    week_start = today_start - dt.timedelta(days=today_start.weekday())
    last_week_start = week_start - dt.timedelta(days=7)
    # News Read: unique article with qualifying dossier_dwell>=5s or source_open per day
    def _parse_utc(value: str) -> dt.datetime | None:
        try:
            d = dt.datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d.astimezone(dt.timezone.utc)
        except Exception:
            return None
    def _to_tz(d: dt.datetime) -> dt.datetime:
        return d.astimezone(tz)
    # Collect unique reads per day
    today_ids: set[str] = set()
    yesterday_ids: set[str] = set()
    for ev in events:
        action = str(ev.get("action") or "")
        if action == "dossier_dwell":
            if int(ev.get("active_ms") or 0) < 5000:
                continue
        elif action not in {"dossier_dwell", "source_open"}:
            # Only qualifying reads: dwell>=5s or source_open (and dossier_dwell already filtered)
            # dossier_open alone is not counted as read per spec (needs dwell or source)
            continue
        if action == "source_open" or (action == "dossier_dwell" and int(ev.get("active_ms") or 0) >= 5000):
            pass
        else:
            continue
        parsed = _parse_utc(ev.get("occurred_at"))
        if not parsed:
            continue
        tz_time = _to_tz(parsed)
        aid = str(ev.get("article_id") or "").strip()
        if not aid:
            continue
        if tz_time >= today_start:
            today_ids.add(aid)
        elif tz_time >= yesterday_start:
            yesterday_ids.add(aid)
    today = len(today_ids)
    yesterday = len(yesterday_ids)
    if yesterday > 0:
        trend = round(((today - yesterday) / yesterday) * 100)
        trend_state = "up" if trend > 0 else "down" if trend < 0 else "stable"
    else:
        trend = None
        trend_state = "new" if today > 0 else "stable"
        if today == 0 and yesterday == 0:
            trend_state = "stable"
    # Likes this week / last week: distinct articles where current reaction == like and updated_at in week
    this_week_ids: set[str] = set()
    last_week_ids: set[str] = set()
    for aid, rec in reaction_events.items():
        if not isinstance(rec, dict) or rec.get("reaction") != "like":
            continue
        parsed = _parse_utc(rec.get("updated_at"))
        if not parsed:
            continue
        tz_time = _to_tz(parsed)
        if tz_time >= week_start:
            this_week_ids.add(str(aid))
        elif tz_time >= last_week_start:
            last_week_ids.add(str(aid))
    this_week = len(this_week_ids)
    last_week = len(last_week_ids)
    if last_week > 0:
        like_trend = round(((this_week - last_week) / last_week) * 100)
        like_state = "up" if like_trend > 0 else "down" if like_trend < 0 else "stable"
    else:
        like_trend = None
        like_state = "new" if this_week > 0 else "stable"
        if this_week == 0 and last_week == 0:
            like_state = "stable"
    # Following total: from saved store via legacy helper? Use REPOSITORY not enough, need saved count
    # We will compute via legacy helper in endpoint, but for summary we approximate via reaction? Instead use saved count passed in
    # For now return 0, endpoint will override with real saved count
    # Active Days: distinct calendar days (viewer tz) with qualifying engagement in the last 30 days.
    # Real per-viewer value derived from the same private event + reaction stores (no demo data).
    active_day_keys: set[str] = set()
    for ev in events:
        parsed = _parse_utc(ev.get("occurred_at"))
        if not parsed:
            continue
        tz_time = _to_tz(parsed)
        # Only count recent engagement (30-day window) to keep the metric meaningful.
        try:
            if (now_tz - tz_time).days > 30:
                continue
        except Exception:
            continue
        action = str(ev.get("action") or "")
        if action == "dossier_dwell":
            if int(ev.get("active_ms") or 0) < 5000:
                continue
        elif action not in {"dossier_dwell", "source_open", "dossier_open", "hide"}:
            # Passive opens + explicit hide both prove the viewer was active that day.
            continue
        active_day_keys.add(tz_time.strftime("%Y-%m-%d"))
    for rec in reaction_events.values():
        if not isinstance(rec, dict):
            continue
        parsed = _parse_utc(rec.get("updated_at"))
        if not parsed:
            continue
        tz_time = _to_tz(parsed)
        try:
            if (now_tz - tz_time).days > 30:
                continue
        except Exception:
            continue
        active_day_keys.add(tz_time.strftime("%Y-%m-%d"))
    active_days_total = len(active_day_keys)
    # Days active in the current calendar month (viewer tz) for the "this month" label.
    month_prefix = now_tz.strftime("%Y-%m")
    active_days_month = len([d for d in active_day_keys if d.startswith(month_prefix)])
    return {
        "news_read": {"today": today, "yesterday": yesterday, "trend_percent": trend, "trend_state": trend_state},
        "likes": {"this_week": this_week, "last_week": last_week, "trend_percent": like_trend, "trend_state": like_state},
        "following": {"total": 0},
        "active_days": {"total_30d": active_days_total, "this_month": active_days_month, "timezone": tz_name},
        "timezone": tz_name,
    }


@router.get("/viewer/activity-summary")
def activity_summary(request: Request, response: Response, tz: str = Query(default="UTC")):
    viewer_key, _ = resolve_viewer(request, response)
    tz_name = _validated_timezone(tz)
    summary = _activity_summary_for_viewer(viewer_key, tz_name)
    # Following total is viewer-private saved anchors
    try:
        legacy = _legacy()
        profile, _ = _profile_and_articles(request)
        saved = legacy.get_viewer_saved_items(request, profile)
        if UNIFIED_CORPUS_ENABLED:
            saved = [
                *legacy.get_viewer_saved_items(request, "default"),
                *legacy.get_viewer_saved_items(request, "broadcast"),
            ]
        summary["following"]["total"] = len(saved) if isinstance(saved, list) else 0
    except Exception:
        summary["following"]["total"] = 0
    return {"status": "success", "activity": summary}


def process_reaction_consensus() -> dict:
    """Persist mature consensus rows and queue one coalesced Bouncer rebuild."""

    candidates = REACTIONS.consensus_candidates(
        REACTION_CONSENSUS_MIN_VOTES,
        REACTION_CONSENSUS_RATIO,
    )
    if not candidates:
        return {"processed": 0, "queued": False}
    legacy = _legacy()
    processed = 0
    for candidate in candidates:
        article = candidate.get("article") or {}
        legacy.save_training_vote(
            article.get("keywords") or [],
            article.get("summary") or article.get("title") or "",
            candidate["label"],
            article.get("title") or "",
            legacy.UNIFIED_PROFILE,
            consensus_article_id=candidate["article_id"],
            consensus_meta={
                "likes": candidate["likes"],
                "dislikes": candidate["dislikes"],
                "total": candidate["total"],
                "ratio": candidate["ratio"],
            },
        )
        REACTIONS.mark_processed(candidate["article_id"], candidate["fingerprint"])
        processed += 1
    if processed:
        legacy.enqueue_bouncer_retrain(legacy.UNIFIED_PROFILE)
    return {"processed": processed, "queued": bool(processed)}


@router.get("/analytics/recommendation-summary")
def recommendation_analytics(request: Request, key: str = Query(default=None)):
    legacy = _legacy()
    legacy.require_analytics_access(request, key)
    return {
        "status": "success",
        **aggregate_quality_metrics(REPOSITORY.root),
    }


@router.get("/briefing/shared/latest")
def shared_briefing(request: Request, include_hero: bool = False):
    hero_extra = [] if include_hero else None
    profile, articles = _profile_and_articles(request, hero_extra)
    return {
        "status": "success" if articles else "empty",
        "result": articles,
        "profile": profile,
        "type": "scheduler",
        "source": "shared",
        "personalization": {"applied": False},
        **({"hero_extra": hero_extra} if include_hero else {}),
    }


@router.get("/for-you")
@router.get("/viewer/for-you", include_in_schema=False)
def for_you(
    request: Request,
    response: Response,
    cursor: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=50),
    include_sections: bool = Query(default=True),
):
    if not FOR_YOU_ENABLED:
        raise HTTPException(status_code=404, detail="For You is not enabled for this deployment.")
    key, _, profile = _resolve(request, response)
    legacy = _legacy()
    serving_profile, articles = _profile_and_articles(request)
    saved = legacy.get_viewer_saved_items(request, profile)
    if UNIFIED_CORPUS_ENABLED:
        saved = [
            *legacy.get_viewer_saved_items(request, "default"),
            *legacy.get_viewer_saved_items(request, "broadcast"),
        ]
    hidden = None
    if RANKING_V2_ENABLED:
        hidden = legacy.get_viewer_hidden_items(request, profile)
        if UNIFIED_CORPUS_ENABLED:
            hidden = [*legacy.get_viewer_hidden_items(request,"default"),
                      *legacy.get_viewer_hidden_items(request,"broadcast")]
    if ADAPTIVE_ENABLED:
        from .adaptive import research_candidates, unified_candidates
        articles = unified_candidates(articles, research_candidates())
    result = SERVICE.build_feed(
        key,
        articles,
        saved,
        cursor=cursor,
        limit=limit,
        viewer_name=str(legacy.get_signed_viewer_display_name(request) or ""),
        entitled_audiences={"all", "technology", "default", "broadcast"},
        **({"hidden_items": hidden} if RANKING_V2_ENABLED else {}),
        **({"adaptive": True} if ADAPTIVE_ENABLED else {}),
    )
    card_items = list(result.get("items") or [])
    if ADAPTIVE_ENABLED:
        card_items.extend(item for section in (result.get("daily_intelligence") or {}).get("sections", {}).values() for item in section)
    reaction_map = REACTIONS.snapshots(key, list(dict.fromkeys(article_id(item) for item in card_items if not item.get("content_type") or item.get("content_type") == "news")))
    for item in card_items:
        item["reactions"] = reaction_map.get(article_id(item), {
            "like_count": 0, "dislike_count": 0, "viewer_reaction": "neutral",
        })
        # Card-list payload: drop full bodies (dossier uses summary) and avoid
        # duplicating identical key_points alongside summary_points.
        item.pop("full_contents", None)
        item.pop("full_content", None)
        try:
            if item.get("key_points") and item.get("key_points") == item.get("summary_points"):
                item.pop("key_points", None)
        except Exception:
            pass
    if not include_sections:
        result.pop("sections", None)
    result.update({"enabled": True, "profile": serving_profile})
    if not cursor and result.get("mode") in {"configured", "learned"}:
        record_discovery_hunt(request, "personalized_feed")
    return result
