"""Build Samsung Internal channels from the unified briefing archive.

This module is intentionally independent from FastAPI and the scheduler.  The
scheduler continues to produce one authoritative briefing stream; this reader
only projects that retained stream into Samsung Global, Samsung Local, and
Sampark channels for the Samsung Internal destination.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
from copy import deepcopy
from pathlib import Path
from typing import Iterable
from functools import lru_cache
from urllib.parse import urlsplit, unquote
from news_scrapper.newsroom_visibility import is_regional_newsroom_only


PROJECTION_CLASSIFIER_VERSION = "samsung-channels-v6-english-representative"
_PROJECTION_CACHE: dict[tuple, dict] = {}
_PROJECTION_CACHE_LOCK = threading.Lock()


SAMSUNG_LOCAL_SOURCE = re.compile(r"\bsamsung[\s_-]+(?:local|india)\b", re.I)
# Official country/regional editions and business newsrooms belong to Global.
# India is separated first by SAMSUNG_LOCAL_SOURCE during projection.
SAMSUNG_GLOBAL_SOURCE = re.compile(
    r"\b(?:sam[\s_-]*mobile|samsung[\s_-]+newsroom|"
    r"samsung[\s_-]+(?:semiconductor|display|sdi|electro[\s_-]*mechanics)[\s_-]+newsroom)\b",
    re.I,
)
SAMPARK_SOURCE = re.compile(r"\bsampark\b", re.I)
SAMSUNG_OUTLET = re.compile(
    r"sammobile|samsung\s+newsroom|samsung\.com|samsungmobilepress|sammyfans|"
    r"samsung\s+(?:semiconductor|display|sdi|electro[\s_-]*mechanics)\s+newsroom",
    re.I,
)
SAMSUNG_TOPIC = re.compile(
    r"\b(?:samsung|galaxy|smartthings|exynos|bixby|one\s+ui|samsung\s+knox|"
    r"samsung\s+display|samsung\s+electronics|samsung\s+semiconductor|"
    r"samsung\s+foundry|samsung\s+sdi|harman)\b",
    re.I,
)
NON_ARTICLE_TITLE = re.compile(
    r"^(?:see\s+all(?:\s+the)?\s+latest|latest|home|news|technology|articles)$",
    re.I,
)


def _text(value) -> str:
    return str(value or "").strip()


def source_names(article: dict) -> list[str]:
    """Return every useful source label without changing the stored record."""

    names: list[str] = []
    for key in ("source", "src", "publisher", "site_name", "source_name"):
        value = _text(article.get(key))
        if value:
            names.append(value)
    for source in article.get("sources") or article.get("source_list") or []:
        if isinstance(source, dict):
            value = _text(
                source.get("name")
                or source.get("title")
                or source.get("source")
                or source.get("publisher")
            )
        else:
            value = _text(source)
        if value:
            names.append(value)
    return list(dict.fromkeys(names))


def is_samsung_local_source(article: dict) -> bool:
    return any(SAMSUNG_LOCAL_SOURCE.search(name) for name in source_names(article))


def is_samsung_global_source(article: dict) -> bool:
    """Require an official worldwide/business newsroom or SamMobile source."""
    return any(
        SAMSUNG_GLOBAL_SOURCE.search(name)
        for name in source_names(article)
    )


def is_sampark_source(article: dict) -> bool:
    return any(SAMPARK_SOURCE.search(name) for name in source_names(article))


def is_samsung_related(article: dict) -> bool:
    title = _text(article.get("title"))
    if not title or NON_ARTICLE_TITLE.fullmatch(title):
        return False
    if is_samsung_local_source(article):
        return True
    names = source_names(article)
    if any(SAMSUNG_OUTLET.search(name) for name in names):
        return True
    # Crawler keyword matches alone are not a sufficient relevance signal: a
    # generic TV article can mention "Samsung Smart TVs" once in a compatibility
    # list and therefore inherit the Samsung keyword.  Restrict Global to the
    # editorial-facing headline/summary fields or a dedicated Samsung outlet.
    haystack = " ".join(
        [
            title,
            _text(article.get("master_summary")),
            _text(article.get("summary")),
            _text(article.get("snippet")),
        ]
    )
    return bool(SAMSUNG_TOPIC.search(haystack))


def samsung_channel(article: dict) -> str | None:
    if is_sampark_source(article):
        return "sampark"
    if is_samsung_local_source(article):
        return "local"
    if ((is_samsung_global_source(article) and is_samsung_related(article))
            or (is_regional_newsroom_only(article) and _text(article.get("title"))
                and not NON_ARTICLE_TITLE.fullmatch(_text(article.get("title"))))):
        return "global"
    return None


def _source_records(article):
    primary = dict(article)
    primary["name"] = article.get("source") or article.get("src") or article.get("publisher")
    result = [primary]
    for field in ("sources", "source_list"):
        values = article.get(field) or []
        if isinstance(values, (str, dict)):
            values = [values]
        result.extend(dict(value) if isinstance(value, dict) else {"name": value}
                      for value in values)
    return result


def _source_name(source):
    return _text(source.get("name") or source.get("source") or source.get("publisher")
                 or source.get("src") or source.get("site_name") or source.get("source_name"))


def _source_link(source):
    return _text(source.get("link") or source.get("url"))


@lru_cache(maxsize=1)
def _newsroom_registry():
    sites = json.loads((Path(__file__).parent / "config" / "sites.json").read_text(encoding="utf-8"))
    names, ids, editions = {}, {}, {}
    for site in sites:
        if not site.get("samsung_official_newsroom"):
            continue
        names[_text(site.get("name")).casefold()] = site
        ids[_text(site.get("id")).casefold()] = site
        parsed = urlsplit(_text(site.get("url")))
        if parsed.hostname == "news.samsung.com":
            editions[parsed.path.strip("/").split("/", 1)[0].casefold()] = site
    return names, ids, editions


def _registered_source(source):
    names, ids, editions = _newsroom_registry()
    try:
        parsed = urlsplit(_source_link(source))
        if parsed.hostname == "news.samsung.com":
            edition = parsed.path.strip("/").split("/", 1)[0].casefold()
            if edition in editions:
                return editions[edition]
    except ValueError:
        pass
    return (names.get(_source_name(source).casefold())
            or ids.get(_text(source.get("source_id")).casefold()) or {})


def distinct_source_count(article):
    """Actual publisher/edition identities, not duplicate pages or claimed counts."""
    identities = set()
    for source in _source_records(article):
        registered = _registered_source(source)
        name = " ".join(_source_name(source).casefold().split())
        if registered:
            identities.add("newsroom:" + str(registered["id"]))
        elif name and name not in {"unknown", "unknown source"}:
            identities.add("name:" + name)
        else:
            try:
                hostname = urlsplit(_source_link(source)).hostname
            except ValueError:
                hostname = None
            if hostname:
                identities.add("host:" + hostname.casefold().removeprefix("www."))
    return len(identities)


def all_news_hero_eligible(article):
    channel = samsung_channel(article)
    if channel == "sampark":
        return False
    if channel in {"local", "global"}:
        return distinct_source_count(article) > 10
    return not is_regional_newsroom_only(article)


def _english_source(source):
    registered = _registered_source(source)
    lang = _text(registered.get("newsroom_language") or source.get("newsroom_language")
                 or source.get("language") or source.get("lang")).casefold().replace("_", "-")
    if lang:
        return lang == "english" or lang.split("-", 1)[0] == "en"
    return _source_name(source).casefold() == "sammobile"


_ENGLISH_WORD = re.compile(
    r"\b(?:the|a|an|and|of|for|to|with|in|on|at|by|from|is|are|has|have|will|"
    r"new|launches|launch|announces|introduces|unveils|brings|expands|reveals|"
    r"introducing|technology|devices|experience|users|customers|available|"
    r"features|smartphone|series|update|innovation|news)\b", re.I)


def _likely_english(value):
    # Conservative legacy fallback, not a language detector or translation.
    text = _text(value)
    return bool(text and not re.search(r"[\u0400-\u052f\u0590-\u0fff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text)
                and _ENGLISH_WORD.search(text))


def _slug_headline(link):
    # Older records lack individual source headlines. A readable English
    # edition URL can provide a display label, not an exact quoted headline.
    try:
        slug = unquote(urlsplit(link).path.rstrip("/").rsplit("/", 1)[-1])
    except ValueError:
        return ""
    slug = re.sub(r"\.(?:html?|aspx?)$", "", slug, flags=re.I)
    words = re.sub(r"[-_]+", " ", slug).strip()
    if len(re.findall(r"[A-Za-z]{2,}", words)) < 3 or not _likely_english(words):
        return ""
    return words[0].upper() + words[1:]


def project_english_card(article, channel):
    """Prefer India English for Local, otherwise verified English coverage.

    Keep the original canonical link, stable share ID, original geographic
    source and all clustered sources. Never modify the archived payload.
    """
    sources = _source_records(article)
    primary = sources[0]
    candidates = [(index, source) for index, source in enumerate(sources)
                  if _english_source(source) and _source_link(source).startswith(("https://", "http://"))]
    def priority(pair):
        index, source = pair
        registered = _registered_source(source)
        india = (_text(registered.get("newsroom_country")).casefold() == "in"
                 or _source_name(source).casefold() == "samsung india newsroom")
        return (0 if channel == "local" and india else 1, index)

    for index, chosen in sorted(candidates, key=priority):
        selected_link = _source_link(chosen)
        selected_name = _source_name(chosen) or _text(_registered_source(chosen).get("name"))
        canonical = _text(article.get("canonical_link") or article.get("link") or article.get("url"))
        out = dict(article)
        out["samsung_original_source"] = _source_name(primary)
        out["samsung_original_title"] = article.get("title") or ""
        out["canonical_link"] = canonical
        out["source"] = out["src"] = selected_name
        out["link"] = out["url"] = selected_link
        out["samsung_display_language"] = "en"
        if index != 0:
            headline = _text(chosen.get("title") or chosen.get("headline"))
            if not headline and _likely_english(article.get("title")):
                headline = _text(article.get("title"))
            if not headline:
                headline = _slug_headline(selected_link)
            if not headline:
                continue
            out["title"] = headline
            if not out.get("id"):
                out["id"] = article.get("title") or canonical
            excerpt = _text(chosen.get("summary") or chosen.get("snippet"))
            lead = _text(article.get("summary_lead") or article.get("summary"))
            if not _likely_english(lead):
                lead = excerpt
            out["summary"] = out["summary_lead"] = lead
            points = article.get("summary_points") or article.get("key_points") or []
            points = [p for p in points if _likely_english(p)] if isinstance(points, list) else []
            out["summary_points"] = out["key_points"] = points
            out["master_summary"] = " ".join([lead, *points]).strip()
            out["ppt_summary"] = out["master_summary"]
            for field in ("full_contents", "full_content", "summary_input", "description", "snippet", "headline"):
                out.pop(field, None)
            for field in ("why_it_matters", "why_matters", "insight", "ai_opinion"):
                if not _likely_english(out.get(field)):
                    out.pop(field, None)
        return out
    return None


def article_date(article: dict, fallback: dt.date | None = None) -> dt.date | None:
    for key in ("date", "published_at", "publishedAt", "first_seen", "generated_at"):
        value = _text(article.get(key))
        if not value:
            continue
        try:
            return dt.date.fromisoformat(value[:10])
        except ValueError:
            continue
    return fallback


def archive_date(path: str | os.PathLike[str]) -> dt.date | None:
    match = re.search(r"briefing_(\d{4}-\d{2}-\d{2})_", Path(path).name)
    if not match:
        return None
    try:
        return dt.date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _article_identity(article: dict) -> str:
    link = _text(article.get("canonical_link") or article.get("link") or article.get("url")).casefold().rstrip("/")
    if link:
        return f"url:{link}"
    title = re.sub(r"\s+", " ", _text(article.get("title")).casefold())
    return f"title:{title}"


def _keyword_count(article: dict) -> int:
    values = article.get("keywords_found") or article.get("keywords") or []
    if not isinstance(values, list):
        values = [values]
    return len({_text(value).casefold() for value in values if _text(value)})


def _rank_key(article: dict) -> tuple:
    dated = article_date(article)
    date_ordinal = dated.toordinal() if dated else 0
    return (
        int(article.get("source_count") or len(source_names(article)) or 1),
        _keyword_count(article),
        float(article.get("importance_score") or 0),
        bool(_text(article.get("image_url") or article.get("top_image"))),
        date_ordinal,
    )


def _read_archives(paths: Iterable[str | os.PathLike[str]], read_payload=None) -> tuple[list[dict], dict]:
    records: list[dict] = []
    dates: list[dt.date] = []
    files_scanned = 0
    for path in sorted(paths, key=lambda value: (archive_date(value) or dt.date.min), reverse=True):
        fallback = archive_date(path)
        try:
            if read_payload is not None:
                payload = read_payload(path)
            else:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
        except (OSError, ValueError, TypeError):
            continue
        if not isinstance(payload, list):
            continue
        files_scanned += 1
        if fallback:
            dates.append(fallback)
        for raw in payload:
            if not isinstance(raw, dict):
                continue
            record = dict(raw)
            dated = article_date(record, fallback)
            if dated:
                record["samsung_internal_date"] = dated.isoformat()
                dates.append(dated)
            records.append(record)
    return records, {
        "files_scanned": files_scanned,
        "oldest_date": min(dates).isoformat() if dates else None,
        "newest_date": max(dates).isoformat() if dates else None,
    }


def _rank_deduplicate(records: Iterable[dict], limit: int | None) -> list[dict]:
    best: dict[str, dict] = {}
    for record in records:
        identity = _article_identity(record)
        if identity in {"url:", "title:"}:
            continue
        existing = best.get(identity)
        if existing is None or _rank_key(record) > _rank_key(existing):
            best[identity] = record
    ranked = sorted(best.values(), key=_rank_key, reverse=True)
    return ranked if limit is None else ranked[:limit]


def _projection_signature(paths: Iterable[str | os.PathLike[str]], limit: int) -> tuple:
    files = []
    for raw_path in paths:
        path = Path(raw_path)
        try:
            stat = path.stat()
            files.append((str(path.resolve()), stat.st_mtime_ns, stat.st_size))
        except OSError:
            files.append((str(path), 0, 0))
    return (PROJECTION_CLASSIFIER_VERSION, int(limit), tuple(sorted(files)))


def build_samsung_internal_feed(
    archive_files: Iterable[str | os.PathLike[str]],
    *,
    limit: int | None = 100,
    read_payload=None,
    signatures=None,
    english_only: bool = False,
) -> dict:
    """Project all retained archives into explicit Samsung Internal channels.

    The retained archive already obeys the configured 30-day history policy,
    so the reader scans every available briefing.  A numeric limit preserves
    the legacy top-N projection.  None returns every qualifying, deduplicated
    article for the Samsung-only paginated endpoint.  No new crawl is started.
    """

    safe_limit = None if limit is None else max(1, min(int(limit), 100))
    archive_paths = list(archive_files)
    signature = ((PROJECTION_CLASSIFIER_VERSION, safe_limit, "sqlite", tuple(sorted(signatures.items())))
                 if signatures is not None else
                 _projection_signature(archive_paths, -1 if safe_limit is None else safe_limit))
    signature = (*signature, bool(english_only))
    with _PROJECTION_CACHE_LOCK:
        cached = _PROJECTION_CACHE.get(signature)
        if cached is not None:
            result = deepcopy(cached)
            result["projection_cache"] = {
                "hit": True,
                "classifier_version": PROJECTION_CLASSIFIER_VERSION,
            }
            return result

    records, metadata = _read_archives(archive_paths, read_payload)
    global_records: list[dict] = []
    local_records: list[dict] = []
    sampark_records: list[dict] = []

    for record in records:
        channel = samsung_channel(record)
        if not channel:
            continue
        record["samsung_internal_channel"] = channel
        if english_only and channel in {"local", "global"}:
            record = project_english_card(record, channel)
            if record is None:
                continue
        if channel == "sampark":
            sampark_records.append(record)
        elif channel == "local":
            local_records.append(record)
        else:
            global_records.append(record)

    global_ranked = _rank_deduplicate(global_records, safe_limit)
    local_ranked = _rank_deduplicate(local_records, safe_limit)
    sampark_ranked = _rank_deduplicate(sampark_records, safe_limit)
    result = {
        "status": "success",
        "source": "unified_retained_briefings",
        "limit_per_channel": safe_limit,
        "global": global_ranked,
        "local": local_ranked,
        "sampark": sampark_ranked,
        "counts": {
            "global": len(global_ranked),
            "local": len(local_ranked),
            "sampark": len(sampark_ranked),
        },
        "archive": metadata,
        "projection_cache": {
            "hit": False,
            "classifier_version": PROJECTION_CLASSIFIER_VERSION,
        },
    }
    with _PROJECTION_CACHE_LOCK:
        _PROJECTION_CACHE.clear()
        _PROJECTION_CACHE[signature] = deepcopy(result)
    return result
