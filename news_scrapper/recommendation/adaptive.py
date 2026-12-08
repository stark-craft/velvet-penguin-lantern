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
        "research_metrics": {str(k)[:80]: v for k, v in metrics.items() if isinstance(v, (int, float)) and math.isfinite(v)},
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


# Onboarding has a different objective from ranking the actual feed:
# maximize visual/topic variety without selecting off-topic images.
_WORD = re.compile(r"[a-z0-9]+", re.I)
_STOP = frozenset("the a an of in to and for on with from by at as is are has have its new latest unveils announces says how what this that will about more than after".split())
_ORGS = re.compile(r"\b(nvidia|jensen huang|openai|anthropic|google|alphabet|microsoft|apple|meta|samsung|tesla|elon musk|amd|intel|tsmc|qualcomm|amazon|huawei|deepseek|broadcom|sony)\b", re.I)
_GENERIC = frozenset({"model", "research", "product", "engineering", "market", "investment", "device", "design", "consumer", "operations", "training", "quality", "production"})


def _headline_tokens(item):
    return frozenset(t for t in _WORD.findall(str(item.get("title") or "").casefold()) if len(t) > 2 and t not in _STOP)


def _subjects(item):
    title = str(item.get("title") or "")
    found = {m.casefold() for m in _ORGS.findall(title)}
    if "jensen huang" in found:
        found.add("nvidia")
    if "elon musk" in found:
        found.add("tesla")
    entities = item.get("entities") or item.get("named_entities") or []
    if isinstance(entities, list):
        for entity in entities:
            if not isinstance(entity, dict):
                continue
            kind = str(entity.get("type") or entity.get("label") or "").upper()
            value = str(entity.get("name") or entity.get("text") or entity.get("value") or "").strip().casefold()
            if kind in {"PERSON", "PER", "ORG", "ORGANIZATION"} and len(value) >= 3 and value in title.casefold():
                found.add(value)
    return found


def _image_of(item):
    for field in ("image_url", "image", "top_image", "thumbnail_url", "og_image", "thumbnail"):
        value = item.get(field)
        if isinstance(value, str) and value.strip():
            try:
                p = urlsplit(value.strip())
                if (p.scheme in {"http", "https"} and p.hostname) or (not p.scheme and not p.netloc and p.path.startswith("/")):
                    return value.strip()
            except ValueError:
                continue
    return ""


def _image_key(value):
    if not value:
        return ""
    try:
        p = urlsplit(value)
        # Resize/tracking query parameters often identify the same photograph.
        return (p.netloc + p.path).rstrip("/").casefold()
    except ValueError:
        return ""


def _world_relevance(item, key):
    if key == "explore":
        return 1.0
    pattern = PATTERNS[key]
    headline = str(item.get("title") or "")
    metadata = " ".join(str(item.get(k) or "") for k in ("category", "vertical"))
    summary = " ".join(str(item.get(k) or "")[:1800] for k in ("summary", "summary_lead"))
    def strength(value):
        return sum(1 if t in _GENERIC else 2 for t in {x.casefold() for x in pattern.findall(value)})
    return 4.0 * strength(headline) + 2.0 * strength(metadata) + .35 * strength(summary)


def _similar_headline(tokens, other):
    if not tokens or not other:
        return False
    return len(tokens & other) / max(1, min(len(tokens), len(other))) >= .72


def onboarding_options(candidates, now=None):
    now = now or dt.datetime.now(UTC)
    ordered = sorted(candidates, key=lambda x: public_importance(x, now), reverse=True)
    worlds = {}
    selected = {}
    used_images, used_subjects, used_ids, used_clusters = set(), set(), set(), set()
    used_titles = []
    metadata = {article_id(x): (_image_of(x), _subjects(x), _headline_tokens(x)) for x in ordered}
    pools = {}
    for key in WORLDS:
        candidates_for_world = [(item, _world_relevance(item, key)) for item in ordered]
        pools[key] = sorted(((item, score) for item, score in candidates_for_world if score > 0),
                            key=lambda pair: (-pair[1], -public_importance(pair[0], now)))
    # Scarcer categories get first choice of a representative photograph.
    assignment = sorted((k for k in WORLDS if k != "explore"),
                        key=lambda k: sum(bool(metadata[article_id(x)][0]) and score >= 2 for x, score in pools[k]))
    for key in [*assignment, "explore"]:
        relevant = pools[key]
        representative = None
        for item, relevance in relevant:
            aid = article_id(item)
            image, subjects, tokens = metadata[aid]
            cluster = str(item.get("cluster_id") or aid)
            if relevance < 2 and key != "explore":
                continue
            if (not image or _image_key(image) in used_images or aid in used_ids or cluster in used_clusters
                    or subjects & used_subjects or any(_similar_headline(tokens, prev) for prev in used_titles)):
                continue
            representative = item
            used_images.add(_image_key(image))
            used_subjects.update(subjects)
            used_ids.add(aid)
            used_clusters.add(cluster)
            used_titles.append(tokens)
            break
        # A distinct topic graphic is preferable to a duplicated executive photo.
        worlds[key] = {"id": key, "label": WORLDS[key][0],
                       "image": _image_of(representative) if representative else "",
                       "headline": str(representative.get("title") or "") if representative else ""}
    # Round-robin relevant candidates, preferring different headlines and
    # subjects. A second pass preserves category choice in sparse editions.
    story_subjects, story_titles, story_clusters = set(), [], set()
    def add_story(item, strict=True):
        aid = article_id(item)
        _, subjects, tokens = metadata[aid]
        cluster = str(item.get("cluster_id") or aid)
        if not aid or aid in selected or cluster in story_clusters:
            return False
        if any(_similar_headline(tokens, prev) for prev in story_titles):
            return False
        if strict and subjects & story_subjects:
            return False
        selected[aid] = item
        story_subjects.update(subjects)
        story_titles.append(tokens)
        story_clusters.add(cluster)
        return True
    for strict in (True, False):
        for _ in range(3):
            for key in WORLDS:
                if key == "explore":
                    continue
                for item, relevance in pools[key]:
                    if relevance >= 2 and add_story(item, strict):
                        break
        # Retain a mixed set of real research artifacts, where available.
        for kind in sorted(KINDS):
            if not any(x.get("content_type") == kind for x in selected.values()):
                for item in ordered:
                    if item.get("content_type") == kind and add_story(item, strict):
                        break
    for item in ordered:
        if len(selected) >= 64:
            break
        add_story(item)
    story_fields = ("title", "content_type", "artifact_id", "source", "src", "category", "research_metrics", "research_momentum", "emerging_signal")
    images = set()
    stories = []
    for aid, item in list(selected.items())[:64]:
        image = _image_of(item)
        image_key = _image_key(image)
        if image_key in images:
            image = ""
        if image:
            images.add(image_key)
        stories.append({**{key: item.get(key) for key in story_fields if item.get(key) is not None},
                        "image_url": image, "article_id": aid, "worlds": sorted(world_matches(item)),
                        "visual_subjects": sorted(metadata[aid][1])})
    return {"worlds": [worlds[key] for key in WORLDS], "stories": stories}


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

    def follow_context(item):
        rec = item.get("recommendation") or {}
        if paused or rec.get("direct_dislike"):
            return {}
        context = rec.get("follow_context")
        if isinstance(context, dict) and context.get("kind") in {"following", "related"}:
            return context
        if "saved_follow_up" in rec.get("reason_codes", []):
            return {"kind": "related"}
        return {}

    def take(items, count):
        if count <= 0:
            return []
        picked = []
        for item in items:
            aid = article_id(item)
            if aid and aid not in used:
                used.add(aid)
                row = compact(item)
                context = follow_context(item)
                if context:
                    row["briefing_follow"] = dict(context)
                picked.append(row)
                if len(picked) >= count:
                    break
        return picked
    news = [x for x in ranked if not x.get("content_type") or x.get("content_type") == "news"]
    recent = [x for x in news if age_days(x, now) is not None and age_days(x, now) <= 3]
    trending = take(sorted(recent or news, key=lambda x: public_importance(x, now), reverse=True), 3)
    eligible = [x for x in ranked if not (x.get("recommendation") or {}).get("direct_dislike")]
    follow = []
    if not paused:
        direct = [x for x in eligible if follow_context(x).get("kind") == "following"]
        direct.sort(key=lambda x: (article_id(x) not in read,
                                   str(follow_context(x).get("saved_at") or "")), reverse=True)
        related = [x for x in eligible if follow_context(x).get("kind") == "related"]
        related.sort(key=lambda x: bool(follow_context(x).get("published_after_follow")), reverse=True)
        follow = take(direct, 3) + take(related, 3)
        follow += take([*direct, *related], 6 - len(follow))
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
