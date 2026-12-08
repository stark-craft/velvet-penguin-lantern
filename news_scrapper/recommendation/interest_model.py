"""For You 2.0: bounded, private, explainable ranking over eligible news.

No remote AI calls, no training writes, no new persisted private interest model.
Only current server-visible candidates may be returned.
"""
from __future__ import annotations

import datetime as dt
import math
import hashlib
import re
from collections import Counter, defaultdict
from functools import lru_cache

from .candidates import article_id
from .scoring import TOPIC_TERMS, OUTCOME_TERMS, source_family, _score100, _freshness
from .preferences import TOPICS, OUTCOMES, SOURCE_FAMILIES
from .semantic import semantic_scores

UTC = dt.timezone.utc
WINDOW_DAYS = 30
POSITIVE = {"research_open": .65, "dossier_open": .12, "why_this_story_open": .25, "source_open": 1.2}
NEGATIVE = {"hide": 3.0, "less_like_this": 3.5, "not_interested": 4.0}
SEARCH_ACTIONS = {"search", "search_intent"}
WORDS = re.compile(r"[a-z0-9]+")
STOP = frozenset("the and for with from this that will news said says about their into more after new have has was were are its not but can than also such technology company".split())
COMPANIES = ("samsung", "nvidia", "openai", "anthropic", "google", "apple", "meta",
             "microsoft", "intel", "amd", "qualcomm", "tsmc", "sony", "lg", "tcl",
             "amazon", "broadcom", "huawei", "tesla", "deepseek", "mistral")
PATTERNS = {
    key: re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(t) for t in sorted(terms)) + r")(?![a-z0-9])")
    for key, terms in {**TOPIC_TERMS, **OUTCOME_TERMS}.items()
}
COMPANY_PATTERNS = {c: re.compile(r"(?<![a-z0-9])"+re.escape(c)+r"(?![a-z0-9])") for c in COMPANIES}


def when(value):
    try:
        parsed = dt.datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return parsed.replace(tzinfo=parsed.tzinfo or UTC).astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        return None


def decay(stamp, now, half_life=10):
    if stamp is None:
        return 0.0
    age = (now-stamp).total_seconds()/86400
    return 2 ** (-max(0, age)/half_life) if -1/24 <= age <= WINDOW_DAYS else 0.0


def text_of(item):
    keywords = item.get("keywords_found") or item.get("keywords") or []
    if not isinstance(keywords, (tuple, list)):
        keywords = [keywords]
    parts = [item.get("title"), item.get("category"), item.get("summary_lead"),
             item.get("summary") or item.get("master_summary"), item.get("vertical"),
             " ".join(map(str, keywords[:40]))]
    return " ".join(str(p or "")[:1800] for p in parts).casefold()[:4000]


@lru_cache(maxsize=4096)
def features(text):
    topics = tuple(k for k in TOPICS if PATTERNS[k].search(text))
    outcomes = tuple(k for k in OUTCOMES if PATTERNS[k].search(text))
    companies = tuple(k for k,p in COMPANY_PATTERNS.items() if p.search(text))
    tokens = frozenset(w for w in WORDS.findall(text) if len(w)>=3 and w not in STOP)
    return topics, outcomes, companies, tokens


def article_features(item):
    topics, outcomes, companies, tokens = features(text_of(item))
    family = source_family(item)
    return (topics, outcomes, companies, family, tokens)


def overlap(a, b):
    return len(a & b) / max(1, len(a | b))


def region_match(item, chosen):
    if not chosen or "balanced" in chosen or {"global", "local"} <= chosen:
        return 0.0
    value = item.get("region") or ""
    if isinstance(value, dict):
        value = value.get("name") or value.get("value") or ""
    value = str(value).casefold()
    local = value in {"india", "local", "india / local"} or "india" in value.split()
    if not value:
        return 0.0
    return float(("local" in chosen and local) or ("global" in chosen and not local))


def dwell_weight(ms):
    try:
        return min(2.5, math.log1p(max(0, min(120000, int(ms)))/5000)*.8) if int(ms)>=5000 else 0.0
    except (ValueError, TypeError, OverflowError):
        return 0.0


def stable_content_key(item):
    link = str(item.get("canonical_link") or item.get("link") or item.get("url") or "").strip().casefold()
    title = str(item.get("title") or "").strip().casefold()
    return hashlib.sha256((link or title).encode()).hexdigest() if link or title else ""


def signal_features(detail):
    # Stored historic metadata may predate V2. Prefer classification of title,
    # not arbitrary historical client-provided tags. Never embed search queries.
    return article_features({"title": str(detail.get("title") or "")[:500],
                             "source_family": detail.get("source_family") or ""})


def build_profile(state, candidates, saved_items, timing_rows, now, hidden_items=None):
    preferences = state.get("preferences") or {}
    paused = bool(state.get("personalization_paused"))
    current = {article_id(a): a for a in candidates}
    groups = {}
    days = set()
    seen_signals = set()
    positive, negative = Counter(), Counter()
    anchors = []
    active_saved = {}
    if paused:
        return positive, negative, anchors, active_saved, 0, 0, set()
    content_ids = defaultdict(set)
    for aid,item in current.items():
        content_ids[stable_content_key(item)].add(aid)
    for item in saved_items or []:
        if not isinstance(item, dict):
            continue
        # The legacy saved store uses a 64-character SHA256 article_key;
        # the briefing may derive its 24-character ID directly from the URL.
        matched = content_ids.get(stable_content_key(item),set())
        aid = next(iter(matched)) if len(matched)==1 else article_id(item)
        if aid:
            active_saved[aid] = {**item, **current.get(aid, {}),
                                 "saved_at":item.get("saved_at")}
    # Each article/day/action has at most one contribution, even if several tabs
    # send the same event. The stronger observed duration replaces the weaker.
    def add(aid, stamp, action, weight, detail, direction=1, half_life=10):
        strength = weight * decay(stamp, now, half_life)
        if not strength or not aid:
            return
        key = (aid, stamp.date().isoformat(), action, direction)
        if key in groups and groups[key][0] >= strength:
            return
        groups[key] = (strength, detail)
    events = state.get("events") if isinstance(state.get("events"),list) else []
    search_topics = set()
    for ev in events[-1200:]:
        if not isinstance(ev, dict) or ev.get("personalization_eligible") is False:
            continue
        action = ev.get("action")
        stamp = when(ev.get("occurred_at"))
        if not decay(stamp, now):
            continue
        detail = ev.get("detail") if isinstance(ev.get("detail"), dict) else {}
        aid = str(ev.get("article_id") or "")
        if action in SEARCH_ACTIONS:
            if not preferences.get("remember_search_history", True):
                continue
            # Only the weak, server-derived taxonomy from search results.
            raw_topics = detail.get("topics")
            raw_outcomes = detail.get("outcomes")
            topics = [t for t in raw_topics if isinstance(t,str) and t in TOPICS][:4] if isinstance(raw_topics,list) else []
            outcomes = [o for o in raw_outcomes if isinstance(o,str) and o in OUTCOMES][:3] if isinstance(raw_outcomes,list) else []
            for feature in [*("t:"+t for t in topics), *("o:"+o for o in outcomes)]:
                key = (feature, stamp.date().isoformat())
                if key not in seen_signals:
                    seen_signals.add(key)
                    positive[feature] += .25 * decay(stamp, now, 4)
            if (now-stamp).days <= 14:
                search_topics.update(topics)
            continue
        if action in POSITIVE:
            add(aid, stamp, action, POSITIVE[action], detail, half_life=7)
        elif action == "dossier_dwell":
            # Same article/day key as the SQLite timing signal.
            add(aid, stamp, action, dwell_weight(ev.get("active_ms")), detail, half_life=7)
        elif action in NEGATIVE:
            # A restored story should no longer produce a hide penalty when
            # the authoritative current hidden list is available.
            if action != "hide" or hidden_items is None:
                add(aid, stamp, "negative_feedback", NEGATIVE[action], detail, -1, 14)
        # Saves/unsaves and current votes are authoritative snapshots, not counts.
        # Approval/select are administrative operations, not personal interest.
    # Analytics supplies ONLY matched, current server-visible content IDs, no
    # research/administrative activity, no private user-entered text.
    for row in timing_rows or []:
        aid = row.get("article_id")
        if aid not in current:
            continue
        stamp = when(row.get("day")+"T12:00:00+00:00") if isinstance(row.get("day"),str) else None
        if stamp and stamp > now:
            stamp = now
        add(aid, stamp, "dossier_dwell", dwell_weight(row.get("active_ms")), {}, half_life=7)
    reactions = state.get("reaction_events") if isinstance(state.get("reaction_events"),dict) else {}
    for aid, record in reactions.items():
        if not isinstance(record, dict) or record.get("personalization_eligible") is False:
            continue
        action = record.get("reaction")
        if action not in ("like", "dislike"):
            continue
        detail = record.get("detail") if isinstance(record.get("detail"), dict) else {}
        add(str(aid), when(record.get("updated_at")), "reaction", 4.5, detail,
            1 if action=="like" else -1, 14)
    for aid,item in active_saved.items():
        # Current saved anchors remain explicit; age only reduces the inferred
        # topic lift, not eligibility for a concrete saved-story follow-up.
        stamp = when(item.get("saved_at")) or now
        add(aid, max(stamp,now-dt.timedelta(days=29)), "follow", 3.0,
            {"title": item.get("title")}, half_life=21)
    # Current private hide state covers every surface, including those
    # without a separate For You telemetry event. Restore removes this lift.
    for item in (hidden_items or [])[:200]:
        if not isinstance(item,dict):
            continue
        matched = content_ids.get(stable_content_key(item),set())
        aid = next(iter(matched)) if len(matched)==1 else article_id(item)
        add(aid, when(item.get("hidden_at")) or now, "negative_feedback", 3.0,
            {"title":item.get("title"),"source_family":source_family(item)}, -1, 14)
    # Cap each article/direction over the entire window. Repeat views can
    # reinforce an interest, but cannot overwhelm distinct stories.
    per_article = defaultdict(list)
    for (aid,day,action,direction),(weight,detail) in groups.items():
        per_article[(aid,direction)].append((weight,day,action,detail))
    for (aid,direction), values in per_article.items():
        values.sort(key=lambda v:(-v[0],v[1],v[2]))
        remaining = 6.0
        for weight, day, action, detail in values[:8]:
            weight = min(weight, remaining)
            if weight <= 0:
                break
            remaining -= weight
            item = current.get(aid) or active_saved.get(aid)
            topics,outcomes,companies,family,_ = article_features(item) if item else signal_features(detail)
            target = positive if direction>0 else negative
            for feature,scale in [(f"t:{t}",1) for t in topics]+[(f"o:{o}",.45) for o in outcomes]+[(f"c:{c}",.9) for c in companies]+[(f"f:{family}",.15)]:
                target[feature] += weight*scale
            if topics or companies or outcomes:
                days.add(day)
            title = str((item or detail).get("title") or "")[:500]
            if title and action not in {"dossier_open","why_this_story_open"}:
                anchors.append((direction, weight, title))
    # At most four distinct anchors on each side; never query private text.
    anchors.sort(key=lambda a:(-a[1],a[2]))
    chosen = []
    for direction in (1,-1):
        used = set()
        for sign,weight,title in anchors:
            if sign!=direction or title.casefold() in used:
                continue
            used.add(title.casefold())
            chosen.append((sign,weight,title))
            if len(used)>=4:
                break
    return positive,negative,chosen,active_saved,len(per_article),len(days),search_topics


def score_v2(articles, state, saved_items, *, now=None, semantic_enabled=False, timing_rows=None, hidden_items=None, adaptive=False):
    now = now or dt.datetime.now(UTC)
    prefs = state.get("preferences") or {}
    paused = bool(state.get("personalization_paused"))
    chosen_topics = set(prefs.get("topics") or []) if not paused else set()
    chosen_outcomes = set(prefs.get("outcomes") or []) if not paused else set()
    chosen_families = set(prefs.get("source_families") or []) if not paused else set()
    chosen_regions = set(prefs.get("regions") or []) if not paused else set()
    positive,negative,anchors,saved,meaningful,days,search_topics = build_profile(state,articles,saved_items,timing_rows,now,hidden_items)
    confidence = min(1.0, meaningful/12)
    served = state.get("served") if isinstance(state.get("served"),dict) else {}
    reactions = state.get("reaction_events") if not paused and isinstance(state.get("reaction_events"),dict) else {}
    saved_features = [(item, article_features(item)) for item in list(saved.values())[:80]]
    ranked = []
    for idx, raw in enumerate(articles):
        item = dict(raw)
        aid = article_id(item)
        topics,outcomes,companies,family,tokens = article_features(item)
        explicit_topics = sorted(set(topics)&chosen_topics)
        explicit_outcomes = sorted(set(outcomes)&chosen_outcomes)
        explicit = min(1, .65*bool(explicit_topics)+.35*bool(explicit_outcomes))
        keys = ["t:"+t for t in topics]+["o:"+o for o in outcomes]+["c:"+c for c in companies]+["f:"+family]
        # Maximum rather than sum avoids rewarding articles merely for having
        # more tags. Saturating strength still learns from a single explicit like.
        affinity = 1-math.exp(-max((positive[k] for k in keys),default=0)/4)
        aversion = 1-math.exp(-max((negative[k] for k in keys),default=0)/4)
        current_vote = reactions.get(aid) if isinstance(reactions.get(aid),dict) else {}
        direct_dislike = current_vote.get("reaction")=="dislike" and current_vote.get("personalization_eligible") is not False
        follow = 0.0
        matched_anchor = None
        for saved_item, (st,so,sc,sf,stok) in saved_features:
            lexical = overlap(tokens,stok)
            if lexical>=.12 and (set(topics)&set(st) or set(companies)&set(sc)):
                strength = min(1,lexical*2)
                if strength > follow:
                    follow = strength
                    matched_anchor = saved_item
        if aid in saved:
            follow = max(follow,.55)
            matched_anchor = saved[aid]
        editorial = _score100(item)
        if not math.isfinite(editorial):
            editorial=.5
        freshness = _freshness(item,now)
        try:
            coverage = min(1,max(1,float(item.get("source_count") or 1))/4)
        except (ValueError,TypeError,OverflowError):
            coverage=.25
        seen_stamp = when((served.get(aid) or {}).get("at")) if isinstance(served.get(aid),dict) else None
        seen = decay(seen_stamp,now,2) if not paused else 0.0
        priority = bool(item.get("institutional_priority")) or editorial>=.75
        score = (.43*editorial+.17*freshness+.10*coverage+.18*explicit+.17*affinity+
                 .04*float(family in chosen_families)+.04*region_match(item,chosen_regions)+.12*follow-
                 .20*aversion-.08*seen-.30*direct_dislike)
        codes,reasons = [],[]
        if adaptive and not paused:
            from .adaptive import adaptive_affinity
            lift, role_match, sample_match = adaptive_affinity(item, prefs, topics, outcomes, family, confidence)
            score += lift
            if role_match:
                codes.append("professional_world")
                reasons.append("Relevant to your professional interests")
            if sample_match:
                codes.append("onboarding_interest")
                reasons.append("Related to intelligence you selected")
        if adaptive and item.get("emerging_signal"):
            score += .075
            codes.append("emerging_signal")
            reasons.append("Unusual recent provider activity; claims not independently verified")
        if explicit_topics:
            codes.append("explicit_topic")
            reasons.append("Matches your "+explicit_topics[0].replace("_"," ")+" preference")
        elif explicit_outcomes:
            codes.append("explicit_outcome")
            reasons.append("Matches your selected "+explicit_outcomes[0].replace("_"," "))
        if follow>=.24:
            codes.append("saved_follow_up")
            reasons.append("Related to a story you saved")
        if set(topics)&search_topics:
            codes.append("search_intent")
            reasons.append("Related to a recent search")
        if affinity>=.35 and not direct_dislike and any(positive[k]>0 for k in keys if not k.startswith("f:")):
            codes.append("learned_interest")
            reasons.append("Related to topics you engaged with")
        if family in chosen_families:
            codes.append("source_preference")
            reasons.append("Matches your preferred source type")
        if priority:
            codes.append("institutional_priority")
            reasons.append("High-priority shared Briefing signal")
        if freshness>.9 or item.get("is_fresh"):
            codes.append("fresh")
            reasons.append("Recently published intelligence")
        if coverage>=.5:
            codes.append("multi_source")
            reasons.append("Supported by multiple sources")
        explore = not paused and bool(prefs.get("surprise_me",True)) and not direct_dislike and aversion<.30 and not explicit and affinity<.30 and not follow
        if explore:
            codes.append("exploration")
            reasons.append("Important outside your usual lane")
        item["recommendation"] = {"score":round(score,6),"raw_score":round(score,6),
            "reason_codes":codes,"reasons":reasons[:3],"starter_mix":not bool(prefs.get("completed_at")),
            "exploration":explore,"seen_before":aid in served,"topics":list(topics) or ["general"],
            "outcomes":list(outcomes),"source_family":family,"original_index":idx,
            "direct_dislike":bool(direct_dislike)}
        if adaptive and not paused and follow >= .24 and matched_anchor:
            # Private saved-store explanation, not a verified event link.
            saved_at = when(matched_anchor.get("saved_at"))
            published = when(item.get("date") or item.get("published_at"))
            item["recommendation"]["follow_context"] = {
                "kind": "following" if aid in saved else "related",
                "anchor_title": str(matched_anchor.get("title") or "")[:420],
                "saved_at": saved_at.isoformat() if saved_at else "",
                "published_after_follow": bool(aid not in saved and published and saved_at and published > saved_at),
            }
        ranked.append(item)
    ranked.sort(key=lambda item:(-item["recommendation"]["score"],item["recommendation"]["original_index"]))
    # Bounded semantic rerank: one local batch, only top candidates and
    # positive/negative anchors, with lexical ranking available on failure.
    used_semantic = False
    if semantic_enabled and anchors and not paused:
        shortlist = ranked[:96]
        scores = semantic_scores([text_of(item) for item in shortlist],anchors)
        if scores is not None:
            used_semantic = True
            for item,(pos,neg) in zip(shortlist,scores):
                rec=item["recommendation"]
                rec["score"]=round(rec["score"]+.10*pos-.12*neg,6)
                if pos>=.45 and not rec["direct_dislike"]:
                    rec["reason_codes"].append("semantic_affinity")
                    if len(rec["reasons"])<3:
                        rec["reasons"].append("Semantically related to your recent interests")
            ranked.sort(key=lambda item:(-item["recommendation"]["score"],item["recommendation"]["original_index"]))
    # Expose a bounded summary of the existing private behavioral model only
    # for the adaptive profile. These are relative affinity signals, not
    # probabilities or explicitly selected preferences. Never expose raw events.
    learned_topics = []
    if adaptive and not paused and meaningful >= 5 and days >= 2:
        for topic in TOPICS:
            key = "t:" + topic
            strength = max(0.0, positive[key] - negative[key])
            affinity = 1 - math.exp(-strength / 4)
            if affinity >= .35:
                learned_topics.append({"id": topic, "affinity": round(affinity, 3)})
        learned_topics.sort(key=lambda item: (-item["affinity"], item["id"]))
    return ranked, {"meaningful_events":meaningful,"session_count":days,
                    **({"learned_topics": learned_topics[:6]} if adaptive else {}),
                    "behavior_confidence":round(confidence,3),"paused":paused,
                    "semantic_affinity_enabled":bool(semantic_enabled),"semantic_used":used_semantic}


def diversify_v2(items, exploration_percent=15, allow_exploration=True):
    """Prioritize two editorial items, then fill top ten with soft diversity
    and an actual exploration target, without removing eligible content."""
    selected, used = [], set()
    publishers, topics = Counter(), Counter()
    target = min(5,max(0,round(10*exploration_percent/100))) if allow_exploration else 0
    def add(item, slot=False):
        aid=article_id(item)
        rec=item["recommendation"]
        rec["exploration_slot"]=slot
        used.add(aid)
        selected.append(item)
        publishers[str(item.get("source") or item.get("src") or "unknown").casefold()]+=1
        topics[(rec["topics"] or ["general"])[0]]+=1
    for item in [i for i in items if "institutional_priority" in i["recommendation"]["reason_codes"] and not i["recommendation"]["direct_dislike"]][:2]:
        add(item)
    while len(selected)<min(10,len(items)):
        remaining=[i for i in items if article_id(i) not in used]
        if not remaining:
            break
        slots=sum(i["recommendation"]["exploration_slot"] for i in selected)
        preferred=[i for i in remaining if not i["recommendation"]["direct_dislike"]] or remaining
        if target>slots and len(selected)>=max(2,10-(target-slots)):
            exploration=[i for i in preferred if i["recommendation"]["exploration"]]
            if exploration:
                preferred=exploration
        diverse=[i for i in preferred if publishers[str(i.get("source") or i.get("src") or "unknown").casefold()]<2 and topics[i["recommendation"]["topics"][0]]<3]
        item=(diverse or preferred)[0]
        add(item, bool(target>slots and item["recommendation"]["exploration"]))
    for item in items:
        if article_id(item) not in used:
            add(item)
    for pos,item in enumerate(selected):
        item["recommendation"]["position"]=pos
    return selected
