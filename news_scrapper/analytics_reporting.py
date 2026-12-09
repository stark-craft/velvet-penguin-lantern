"""Bounded Analytics 2.0 reports. Authorization is enforced by HTTP callers."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
import json
import re

from news_scrapper.engagement_time import IST, day_bounds, summarize_intervals
from news_scrapper.activity_store import digest, projected_detail

MAX_DAYS = 30
VIEWER_RE = re.compile(r"^(browser|legacy_device):[a-f0-9]{64}$")
READ_ACTIONS = ("dossier_dwell", "source_open")


def date_range(first=None, last=None, *, today=None):
    today = today or datetime.now(IST).date()
    start = date.fromisoformat(first) if first else today
    end = date.fromisoformat(last) if last else today
    if start > end or end > today or start < today - timedelta(days=MAX_DAYS-1):
        raise ValueError("Choose a range within the last 30 calendar days (IST).")
    days = [(start + timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
    lower = day_bounds(days[0])[0]
    upper = day_bounds(days[-1])[1]
    return days, lower, upper


def _utc_stamp(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def _event_day(value):
    return datetime.fromisoformat(value).astimezone(IST).date().isoformat()


def _base_viewer():
    return {"active_ms": 0, "idle_ms": 0, "events": 0, "actions": Counter(),
            "workspace_ms": Counter(), "sessions": 0, "last_activity": "",
            "active_days": set(), "articles": {}, "session_details": []}


def _content_key(detail):
    return str(detail.get("article_id") or detail.get("article_key") or detail.get("id")
               or ("title:" + digest(detail["title"]) if detail.get("title") else ""))


def _safe_detail(action, raw):
    try:
        return projected_detail(action, json.loads(raw))
    except (TypeError, ValueError):
        return {}


def report(store, first=None, last=None, *, viewer_id=None, include_viewers=False,
           limit=100, offset=0, action=None, today=None, current_viewer_ids=None):
    days, lower, upper = date_range(first, last, today=today)
    if viewer_id is not None and not VIEWER_RE.fullmatch(viewer_id):
        raise ValueError("Invalid viewer identifier.")
    if viewer_id and not include_viewers:
        raise ValueError("Individual activity is restricted.")
    if viewer_id and current_viewer_ids is not None and viewer_id not in current_viewer_ids:
        raise ValueError("That identity is not a current Knox employee record.")
    begin, end = _utc_stamp(lower), _utc_stamp(upper)
    daily = {day: {"day": day, "active_ms": 0, "idle_ms": 0, "events": 0,
                   "viewers": set()} for day in days}
    viewers = defaultdict(_base_viewer)
    content = {}
    reads = set()
    legacy_actions = Counter()
    actions = Counter()
    navigation = Counter()
    for_you = Counter()
    with closing(store._connect()) as db, db:
        db.execute("BEGIN")
        where = "occurred_at >= ? AND occurred_at < ? AND legacy_timestamp IS NULL"
        params = [begin, end]
        if viewer_id:
            where += " AND viewer_id = ?"
            params.append(viewer_id)
        for vid, stamp, event_action, raw in db.execute(
            "SELECT viewer_id, occurred_at, action, detail_json FROM activity_events WHERE " + where,
            params,
        ):
            day = _event_day(stamp)
            if day not in daily:
                continue
            if current_viewer_ids is not None and vid not in current_viewer_ids:
                legacy_actions[event_action] += 1
                continue
            v = viewers[vid]
            v["events"] += 1
            v["actions"][event_action] += 1
            v["active_days"].add(day)
            v["last_activity"] = max(v["last_activity"], stamp)
            daily[day]["events"] += 1
            daily[day]["viewers"].add(vid)
            actions[event_action] += 1
            detail = _safe_detail(event_action, raw)
            if event_action in {"workspace_visit", "samsung_navigation"}:
                key = detail.get("navigation") or detail.get("surface")
                if detail.get("kind") and detail.get("location"):
                    key = "Samsung " + detail["kind"] + ": " + detail["location"]
                elif event_action == "samsung_navigation" and key:
                    key = "Samsung: " + key
                if key:
                    navigation[key] += 1
            if detail.get("surface") == "for_you":
                for_you[event_action] += 1
            if event_action in {"dossier_open", "article_click", "dossier_dwell", "source_open",
                                "like", "dislike", "save_for_later", "qualified_impression",
                                "research_open"}:
                key = _content_key(detail)
                if key:
                    row = content.setdefault(key, {"article_id": key, "title": "", "actions": Counter(),
                                                  "active_ms": 0})
                    row["actions"][event_action] += 1
                    if detail.get("title"):
                        row["title"] = detail["title"]
                    if event_action == "source_open" or (event_action == "dossier_dwell"
                            and detail.get("active_ms", 0) >= 5000):
                        reads.add((vid, day, key))
        where_time = "end_ms > ? AND start_ms < ?"
        time_params = [lower, upper]
        if viewer_id:
            where_time += " AND viewer_id = ?"
            time_params.append(viewer_id)
        cursor = db.execute(
            "SELECT viewer_id,start_ms,end_ms,surface,state,article_id,title FROM engagement_intervals "
            "WHERE " + where_time + " ORDER BY viewer_id,start_ms", time_params)
        for vid, group in groupby(cursor, key=lambda r: r[0]):
            if current_viewer_ids is not None and vid not in current_viewer_ids:
                continue
            rows = [r[1:] for r in group]
            result = summarize_intervals(rows, lower, upper)
            v = viewers[vid]
            v["active_ms"] += result["active_ms"]
            v["idle_ms"] += result["idle_ms"]
            v["workspace_ms"].update(result["workspace_ms"])
            v["sessions"] += len(result["sessions"])
            if result["sessions"]:
                v["last_activity"] = max(v["last_activity"], _utc_stamp(result["sessions"][-1]["end_ms"]))
            if viewer_id:
                v["session_details"] = result["sessions"][-200:]
                v["articles"] = result["articles"]
            for row in result["articles"]:
                key = row["article_id"]
                item = content.setdefault(key, {"article_id": key, "title": "", "actions": Counter(),
                                                "active_ms": 0})
                item["active_ms"] += row["active_ms"]
                if row["title"]:
                    item["title"] = row["title"]
            # Split once into day buckets, then deduplicate each day's spans.
            by_day = defaultdict(list)
            for row in rows:
                a, b = max(row[0], lower), min(row[1], upper)
                if a >= b:
                    continue
                d1 = datetime.fromtimestamp(a/1000, IST).date()
                d2 = datetime.fromtimestamp((b-1)/1000, IST).date()
                by_day[d1.isoformat()].append(row)
                if d2 != d1:
                    by_day[d2.isoformat()].append(row)
            for day, spans in by_day.items():
                lo, hi = day_bounds(day)
                segment = summarize_intervals(spans, lo, hi)
                daily[day]["active_ms"] += segment["active_ms"]
                daily[day]["idle_ms"] += segment["idle_ms"]
                daily[day]["viewers"].add(vid)
                if segment["active_ms"]:
                    v["active_days"].add(day)
        if not viewer_id:
            legacy_actions.update(dict(db.execute(
                "SELECT action,COUNT(*) FROM activity_events WHERE occurred_at IS NULL "
                "AND recorded_day BETWEEN ? AND ? GROUP BY action", (days[0], days[-1]))))
        timeline = []
        total = 0
        if viewer_id:
            if action:
                where += " AND action = ?"
                params.append(action)
            total = db.execute("SELECT COUNT(*) FROM activity_events WHERE " + where, params).fetchone()[0]
            for stamp, event_action, profile, raw in db.execute(
                "SELECT occurred_at,action,profile,detail_json FROM activity_events WHERE " + where
                + " ORDER BY occurred_at DESC,event_id DESC LIMIT ? OFFSET ?",
                [*params, min(max(int(limit), 1), 200), max(int(offset), 0)],
            ):
                timeline.append({"occurred_at": stamp, "action": event_action, "profile": profile,
                                 "detail": _safe_detail(event_action, raw)})
    workspace = Counter()
    for v in viewers.values():
        workspace.update(v["workspace_ms"])
    output = {
        "from": days[0], "to": days[-1], "timezone": "Asia/Kolkata",
        "identity_scope": "knox" if current_viewer_ids is not None else "legacy",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "totals": {"viewers": len(viewers), "active_ms": sum(v["active_ms"] for v in viewers.values()),
                   "idle_ms": sum(v["idle_ms"] for v in viewers.values()),
                   "events": sum(actions.values()), "sessions": sum(v["sessions"] for v in viewers.values()),
                   "qualified_reads": len(reads)},
        "actions": dict(actions), "workspace_ms": dict(workspace), "navigation": dict(navigation),
        "for_you": dict(for_you),
        "daily": [{**row, "viewers": len(row["viewers"])} for row in daily.values()],
        "content": sorted(content.values(), key=lambda row: (-row["active_ms"],
                          -sum(row["actions"].values()), row["article_id"]))[:100],
        "legacy": {"events": sum(legacy_actions.values()), "actions": dict(legacy_actions)},
    }
    if include_viewers:
        # Never serialize unbounded individual activity or expose raw principals.
        output["viewers"] = [{
            "viewer_id": vid, "identity_kind": vid.split(":")[0],
            "active_ms": v["active_ms"], "idle_ms": v["idle_ms"], "events": v["events"],
            "sessions": v["sessions"], "active_days": len(v["active_days"]),
            "last_activity": v["last_activity"], "actions": dict(v["actions"]),
            "workspace_ms": dict(v["workspace_ms"]),
        } for vid, v in sorted(viewers.items(), key=lambda pair: (-pair[1]["active_ms"], pair[0]))]
    if viewer_id:
        v = viewers.get(viewer_id, _base_viewer())
        output["timeline"] = {"items": timeline, "total": total, "offset": offset, "limit": limit}
        output["article_times"] = v["articles"][:200] if isinstance(v["articles"], list) else []
        output["sessions"] = v["session_details"]
    return output
