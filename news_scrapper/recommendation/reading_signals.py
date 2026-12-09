"""Convert measured foreground reading into bounded canonical article signals."""
from collections import defaultdict
import datetime as dt

from news_scrapper.activity_store import digest
from news_scrapper.engagement_time import summarize_intervals
from .candidates import article_id
from .interest_model import when, stable_content_key
NEWS_SURFACES = {"for_you","all_news","shared_briefing","samsung_news","search","search_results","following"}


def reading_signals(store, viewer_key, state, articles, now):
    if state.get("personalization_paused") or not store:
        return []
    lower=now-dt.timedelta(days=30)
    resumed=when(state.get("timing_resume_at"))
    if resumed:
        lower=max(lower,resumed)
    start,end=int(lower.timestamp()*1000),int(now.timestamp()*1000)
    aliases=defaultdict(set)
    for item in articles:
        aid=article_id(item)
        if not aid:
            continue
        values=[aid]+[str(item.get(key) or "").strip() for key in
                     ("article_id","article_key","id","canonical_link","link","url")]
        # The timing hook uses this title-prefixed fallback only without an ID.
        values.append("title:"+str(item.get("title") or ""))
        values.append(stable_content_key(item))
        for value in values:
            if not value:
                continue
            if "://" in value or "@" in value:
                value="ref:"+digest(value[:2000])
            aliases[value[:256]].add(aid)
    rows=store.recommendation_read_intervals(viewer_key,start,end)
    # Include every interval, even workspace-only or unresolved ones, so the
    # server's overlap allocation never double counts two simultaneous dossiers.
    by_day=defaultdict(list)
    for left,right,surface,status,ref,title in rows:
        matches=aliases.get(ref,set())
        aid=next(iter(matches)) if len(matches)==1 and status=="active" and surface in NEWS_SURFACES else ""
        row=(left,right,surface,status,aid,"")
        first_day=dt.datetime.fromtimestamp(left/1000,dt.timezone.utc).date()
        last_day=dt.datetime.fromtimestamp((right-1)/1000,dt.timezone.utc).date()
        by_day[first_day].append(row)
        if last_day!=first_day:
            by_day[last_day].append(row)
    results=[]
    day=lower.date()
    while day<=now.date():
        midnight=dt.datetime.combine(day,dt.time.min,tzinfo=dt.timezone.utc)
        a=max(start,int(midnight.timestamp()*1000))
        b=min(end,int((midnight+dt.timedelta(days=1)).timestamp()*1000))
        if a<b:
            data=summarize_intervals(by_day.get(day,[]),a,b)
            durations=defaultdict(int)
            for row in data["articles"]:
                durations[row["article_id"]]+=row["active_ms"]
            results.extend({"day":day.isoformat(),"article_id":aid,"active_ms":min(ms,120000)}
                           for aid,ms in durations.items() if ms>=5000)
        day+=dt.timedelta(days=1)
    return results


def recorded_news_reads(state, timing_rows=()):
    """Private read markers using the same >=5s/source-open rule as activity.
    Do not treat impressions, dossier opens, likes or research opens as reads.
    Timing rows have already been scoped to the current viewer and candidates.
    """
    if state.get("personalization_paused"):
        return set()
    reads = set()

    def qualifying_dwell(row):
        try:
            return float(row.get("active_ms") or 0) >= 5000
        except (ValueError, TypeError, OverflowError):
            return False

    for event in state.get("events") or []:
        if not isinstance(event, dict) or event.get("personalization_eligible") is False:
            continue
        aid = str(event.get("article_id") or "")
        action = event.get("action")
        if aid and (action == "source_open" or
                    (action == "dossier_dwell" and qualifying_dwell(event))):
            reads.add(aid)
    for row in timing_rows or []:
        if isinstance(row, dict) and row.get("article_id") and qualifying_dwell(row):
            reads.add(str(row["article_id"]))
    return reads
