"""Opt-in For You adaptive intelligence: local provider snapshots and daily edition.

No provider refresh, remote inference, or per-viewer global publication writes.
Provider listings are observations, not verification of their claims.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import os
import re
from functools import lru_cache
import threading
import time
from urllib.parse import urlsplit

from .candidates import article_id
from .scoring import _freshness, _score100, article_topics, article_outcomes, source_family

UTC = dt.timezone.utc
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
LOG = logging.getLogger(__name__)

WORLDS = {
    "software": ("Software & Engineering", ("software", "developer", "programming", "compiler", "framework", "api", "open source", "cloud", "security", "engineering")),
    "ai_research": ("AI & Research", ("artificial intelligence", "ai", "llm", "model", "machine learning", "inference", "research", "neural", "agent")),
    "hardware": ("Hardware & Electronics", ("semiconductor", "chip", "gpu", "processor", "display", "oled", "memory", "sensor", "electronics")),
    "product_design": ("Product & Design", ("product", "design", "user experience", "interface", "mobile", "device", "foldable", "consumer")),
    "strategy": ("Business & Strategy", ("strategy", "competitive", "competitor", "market", "partnership", "acquisition", "regulation", "investment")),
    "people": ("People & Talent", ("talent", "workforce", "hiring", "recruitment", "employee", "skills", "training", "human resources", "workplace", "productivity")),
    "finance": ("Finance & Operations", ("finance", "financial", "revenue", "cost", "supply chain", "operations", "investment", "market", "procurement")),
    "manufacturing": ("Manufacturing & Quality", ("manufacturing", "factory", "robotics", "automation", "quality", "yield", "production", "supply chain")),
    "explore": ("Explore Everything", ()),
}
KINDS = {"repository", "paper", "model", "dataset", "patent"}
PATTERNS = {k: re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, terms)) + r")(?![a-z0-9])", re.I)
            for k, (_, terms) in WORLDS.items() if terms}
_CACHE_LOCK = threading.Lock()
_CACHE_AT = 0.0
_CACHE: tuple[dict, ...] = ()


def number(value, default=0.0):
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError, OverflowError):
        return default


def stamp(value):
    try:
        result = dt.datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return result if result.tzinfo else result.replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def published_stamp(item):
    raw = item.get("date") or item.get("published") or item.get("published_at")
    if isinstance(raw, str) and len(raw) == 10 and item.get("time"):
        combined = stamp(raw + "T" + str(item["time"]))
        if combined:
            return combined
    return stamp(raw)


def age_days(item, now):
    date = published_stamp(item)
    return max(0.0, (now - date).total_seconds() / 86400) if date else None


@lru_cache(maxsize=8192)
def _world_matches(text):
    return frozenset(k for k, pattern in PATTERNS.items() if pattern.search(text))


def world_matches(item):
    text = " ".join(str(item.get(k) or "")[:1800] for k in ("title", "summary", "summary_lead", "category", "vertical"))
    return _world_matches(text)


def public_importance(item, now):
    # Coverage + editorial importance + recency, independent of user profile.
    # This is an attention proxy, not measured worldwide traffic.
    coverage = min(1.0, max(0.0, number(item.get("source_count"), 1) - 1) / 4)
    return .50 * _score100(item) + .30 * _freshness(item, now) + .20 * coverage


def adapt_artifact(raw, now=None):
    now = now or dt.datetime.now(UTC)
    kind = str(raw.get("kind") or "")
    ident = str(raw.get("id") or "").strip()
    title = str(raw.get("title") or "").strip()
    summary = str(raw.get("summary") or "")[:1200]
    url = str(raw.get("url") or "")
    if kind not in KINDS or not ident or len(ident) > 300 or not title or raw.get("starter_snapshot"):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
    except ValueError:
        return None
    # Do not promote purported stolen/proprietary weights or leaked data.
    if re.search(r"\b(leaked|stolen|exfiltrated)\b", title + " " + summary, re.I):
        return None
    published = raw.get("published_at") or raw.get("updated_at")
    published_dt = stamp(published)
    updated_dt = stamp(raw.get("updated_at")) or published_dt
    if not published_dt or not updated_dt or updated_dt > now + dt.timedelta(days=1):
        return None
    updated_age = max(0, (now - updated_dt).total_seconds() / 86400)
    # Old, inactive artifacts are not new intelligence.
    if updated_age > 45:
        return None
    metrics = raw.get("metrics") if isinstance(raw.get("metrics"), dict) else {}
    adoption = max((max(0, number(v)) for v in metrics.values()), default=0)
    momentum = number(raw.get("momentum")) if raw.get("momentum") is not None else None
    momentum_strength = min(1, math.log1p(max(0, momentum or 0)) / math.log(101))
    adoption_strength = min(1, math.log1p(adoption) / math.log(10001))
    recency = max(0, 1 - updated_age / 30)
    score = min(83, round(34 + 24 * recency + 12 * adoption_strength + 13 * momentum_strength))
    emerging = updated_age <= 7 and adoption >= 10 and momentum is not None and momentum >= 30
    return {
        "article_key": f"research:{kind}:{ident}", "id": f"research:{kind}:{ident}",
        "content_type": kind, "artifact_id": ident, "title": title[:420],
        "summary": summary, "summary_lead": summary, "date": published,
        "artifact_updated_at": raw.get("updated_at") or published,
        "category": str(raw.get("category") or "Research"),
        "source": str(raw.get("source") or kind), "source_family": "research",
        "url": url, "link": url, "audiences": ["all"], "source_count": 1,
        "signal_score": score, "research_momentum": momentum,
        "research_status": "Provider listing · claims not independently verified",
        "emerging_signal": emerging, "image_url": "",
    }


def research_candidates():
    global _CACHE_AT, _CACHE
    now_mono = time.monotonic()
    if _CACHE_AT and now_mono - _CACHE_AT < 60:
        return list(_CACHE)
    with _CACHE_LOCK:
        now_mono = time.monotonic()
        if _CACHE_AT and now_mono - _CACHE_AT < 60:
            return list(_CACHE)
        try:
            from venture_lens.discovery import venture_discovery_service
            snapshot = venture_discovery_service.discovery()
            now = dt.datetime.now(UTC)
            found = {}
            for lane in ("repositories", "papers", "models", "datasets", "patents"):
                candidates = []
                for raw in (snapshot.get("lanes") or {}).get(lane, []):
                    if not isinstance(raw, dict):
                        continue
                    candidate = adapt_artifact(raw, now)
                    if candidate:
                        candidates.append(candidate)
                candidates.sort(key=lambda x: (x["emerging_signal"], x["signal_score"]), reverse=True)
                for item in candidates[:40]:
                    found[article_id(item)] = item
            _CACHE = tuple(found.values())
        except Exception:
            LOG.exception("Adaptive research snapshot unavailable")
            _CACHE = ()
        _CACHE_AT = now_mono
        return list(_CACHE)


def research_refresh_loop(stop):
    """One shared worker, independent of news scheduler runs and UI traffic."""
    global _CACHE_AT
    try:
        interval = max(60, min(3600, int(os.getenv("FOR_YOU_RESEARCH_REFRESH_CHECK_SECONDS", "300"))))
    except ValueError:
        interval = 300
    while not stop.is_set():
        try:
            from venture_lens.discovery import venture_discovery_service
            for name in venture_discovery_service.stale_providers():
                if stop.is_set():
                    break
                if name not in {"github", "arxiv", "openalex", "huggingface", "epo"}:
                    continue
                try:
                    venture_discovery_service.refresh_provider(name)
                    with _CACHE_LOCK:
                        _CACHE_AT = 0.0
                except Exception:
                    LOG.exception("Research provider refresh failed: %s", name)
        except Exception:
            LOG.exception("Research refresh check failed")
        stop.wait(interval)


def unified_candidates(news, research):
    # Preserve the existing news entitlement filtering and order. An identical
    # provider URL already represented by a news entry is not repeated.
    result = list(news)
    urls = {str(x.get("link") or x.get("url") or "").rstrip("/").casefold() for x in news}
    for item in research:
        key = str(item.get("url") or "").rstrip("/").casefold()
        if key and key not in urls:
            result.append(item)
            urls.add(key)
    return result


def compact(item):
    # Keep news dossier summary, IDs and provenance; never send scraped bodies.
    return {k: v for k, v in item.items() if k not in {"full_content", "full_contents"}}


def onboarding_options(candidates, now=None):
    now = now or dt.datetime.now(UTC)
    ordered = sorted(candidates, key=lambda x: public_importance(x, now), reverse=True)
    worlds = []
    selected = {}
    for key, (label, _) in WORLDS.items():
        relevant = [item for item in ordered if key == "explore" or key in world_matches(item)]
        image_item = next((item for item in relevant if item.get("image_url") or item.get("image") or item.get("top_image")), None)
        representative = image_item or next(iter(relevant), None)
        worlds.append({"id": key, "label": label, "image": (representative or {}).get("image_url") or (representative or {}).get("image") or (representative or {}).get("top_image") or "", "headline": (representative or {}).get("title") or ""})
        for item in relevant[:4]:
            selected[article_id(item)] = item
    for item in ordered[:12]:
        selected.setdefault(article_id(item), item)
    story_fields = ("title", "image_url", "image", "top_image", "content_type", "artifact_id", "source", "category")
    return {"worlds": worlds, "stories": [{**{key: item.get(key) for key in story_fields if item.get(key)}, "article_id": aid, "worlds": sorted(world_matches(item))}
                                          for aid, item in selected.items()][:48]}


def onboarding_profile(worlds, selected_ids, candidates):
    by_id = {article_id(x): x for x in candidates}
    roles = list(dict.fromkeys(x for x in worlds if isinstance(x, str) and x in WORLDS))[:9]
    if "explore" in roles:
        roles = []
    ids = list(dict.fromkeys(x for x in selected_ids if isinstance(x, str) and x in by_id))[:12]
    if any(not isinstance(x, str) or x not in by_id for x in selected_ids):
        raise ValueError("Some selections are no longer available. Refresh and try again.")
    items = [by_id[x] for x in ids]
    return {
        "professional_worlds": roles,
        "onboarding_story_ids": ids,
        "onboarding_topics": sorted({t for item in items for t in article_topics(item) if t != "general"}),
        "onboarding_outcomes": sorted({t for item in items for t in article_outcomes(item)}),
        "onboarding_families": sorted({source_family(item) for item in items}),
    }


def adaptive_affinity(item, preferences, topics, outcomes, family, confidence):
    roles = set(preferences.get("professional_worlds") or [])
    role_match = bool(roles & world_matches(item))
    topic_match = bool(set(topics) & set(preferences.get("onboarding_topics") or []))
    outcome_match = bool(set(outcomes) & set(preferences.get("onboarding_outcomes") or []))
    source_match = family in (preferences.get("onboarding_families") or [])
    # Professional role becomes less influential as reliable engagement accrues.
    lift = (.15 * role_match + .10 * topic_match + .04 * outcome_match + .015 * source_match) * (1 - .70 * confidence)
    return lift, role_match, topic_match or outcome_match


def daily_intelligence(ranked, state, previous_visit, now=None):
    now = now or dt.datetime.now(UTC)
    used = set()
    paused = bool(state.get("personalization_paused"))
    events = state.get("events") or []
    read = {str(e.get("article_id") or "") for e in events if isinstance(e, dict) and
            (e.get("action") in {"source_open", "research_open"} or
             (e.get("action") == "dossier_dwell" and number(e.get("active_ms")) >= 5000))}
    prior = stamp(previous_visit)
    def take(items, count):
        picked = []
        for item in items:
            aid = article_id(item)
            if aid and aid not in used:
                used.add(aid)
                picked.append(compact(item))
                if len(picked) >= count:
                    break
        return picked
    news = [x for x in ranked if not x.get("content_type") or x.get("content_type") == "news"]
    recent = [x for x in news if age_days(x, now) is not None and age_days(x, now) <= 3]
    trending = take(sorted(recent or news, key=lambda x: public_importance(x, now), reverse=True), 3)
    eligible = [x for x in ranked if not (x.get("recommendation") or {}).get("direct_dislike")]
    follow = take((x for x in eligible if "saved_follow_up" in (x.get("recommendation") or {}).get("reason_codes", [])), 2) if not paused else []
    emerging = take((x for x in eligible if x.get("emerging_signal")), 3)
    missed = take((x for x in eligible if prior and article_id(x) not in read and
                   published_stamp(x) and published_stamp(x) > prior), 3) if not paused else []
    personalized_codes = {"explicit_topic", "explicit_outcome", "learned_interest", "semantic_affinity", "professional_world", "onboarding_interest", "saved_follow_up"}
    relevant = [x for x in eligible if personalized_codes & set((x.get("recommendation") or {}).get("reason_codes", []))]
    personal = take([*relevant, *eligible], 4) if not paused else []
    sections = {"trending": trending, "personal": personal, "emerging": emerging, "missed": missed, "following": follow}
    if not paused:
        for items in sections.values():
            for item in items:
                item["briefing_read_state"] = "recorded" if article_id(item) in read else "not_recorded"
    return {"date": now.astimezone(IST).date().isoformat(), "sections": sections,
            "trending_basis": "Recent editorial importance and breadth of source coverage, independent of personal interests",
            "last_visit_at": previous_visit, "count": sum(map(len, sections.values())),
            "personalization_paused": paused}
