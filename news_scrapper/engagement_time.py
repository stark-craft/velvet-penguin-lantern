"""Bounded foreground telemetry and overlap-safe IST daily summaries."""

from datetime import datetime, timedelta, timezone
import heapq

IST = timezone(timedelta(hours=5, minutes=30))
MAX_INTERVAL_MS = 20_000
MAX_LATE_MS = 300_000
SESSION_GAP_MS = 30 * 60_000


def day_bounds(day):
    start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=IST)
    return int(start.timestamp() * 1000), int((start + timedelta(days=1)).timestamp() * 1000)


def validate_interval(value, now_ms, surfaces):
    if not isinstance(value, dict):
        return None
    start, end = value.get("start_ms"), value.get("end_ms")
    surface, state = value.get("surface"), value.get("state")
    if type(start) is not int or type(end) is not int:
        return None
    if not isinstance(surface, str) or surface not in surfaces or state not in ("active", "idle"):
        return None
    if not 0 < end - start <= MAX_INTERVAL_MS:
        return None
    if start < now_ms - MAX_LATE_MS or end > now_ms + 2000:
        return None
    # A slightly fast client clock cannot credit future activity.
    end = min(end, now_ms)
    if end <= start:
        return None
    article_id, title = "", ""
    if state == "active":
        article_id = value.get("article_id")
        article_id = article_id.strip()[:2000] if isinstance(article_id, str) else ""
        title = value.get("title")
        title = title.strip()[:256] if article_id and isinstance(title, str) else ""
    return start, end, surface, state, article_id, title


def summarize_intervals(rows, lower, upper):
    """Assign each millisecond at most once, even with overlapping tabs.

    Active beats idle; latest-starting interval wins among equal states.
    Stable tie-breakers keep output independent of arrival order.
    Rows are (start_ms, end_ms, surface, state, article_id, title).
    """
    spans = []
    for start, end, surface, state, article, title in rows:
        left, right = max(start, lower), min(end, upper)
        if left < right:
            spans.append((left, right, surface, state, article, title, start))
    spans.sort()
    boundaries = sorted({v for row in spans for v in row[:2]})
    heap = []
    index = 0
    active_ms = idle_ms = 0
    workspaces, articles, sessions = {}, {}, []
    for left, right in zip(boundaries, boundaries[1:]):
        while index < len(spans) and spans[index][0] <= left:
            start, end, surface, state, article, title, original_start = spans[index]
            heapq.heappush(heap, (0 if state == "active" else 1, -original_start,
                                  surface, article, title, end, index))
            index += 1
        while heap and heap[0][5] <= left:
            heapq.heappop(heap)
        if not heap:
            continue
        priority, _, surface, article, title, _, _ = heap[0]
        duration = right - left
        if not sessions or left - sessions[-1]["end_ms"] >= SESSION_GAP_MS:
            sessions.append({"start_ms": left, "end_ms": right, "active_ms": 0, "idle_ms": 0})
        session = sessions[-1]
        session["end_ms"] = right
        if priority == 0:
            active_ms += duration
            session["active_ms"] += duration
            workspaces[surface] = workspaces.get(surface, 0) + duration
            if article:
                entry = articles.setdefault((surface, article), {
                    "surface": surface, "article_id": article, "title": title, "active_ms": 0,
                })
                entry["active_ms"] += duration
                if title:
                    entry["title"] = title
        else:
            idle_ms += duration
            session["idle_ms"] += duration
    return {
        "active_ms": active_ms, "idle_ms": idle_ms, "workspace_ms": workspaces,
        "articles": sorted(articles.values(), key=lambda a: (-a["active_ms"], a["article_id"])),
        "sessions": sessions,
    }
