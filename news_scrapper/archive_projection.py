"""Small, reader-ready archive search projection; never include raw article bodies."""

# Match normalizeArticle and the shared ArticleModal's display contract.
# Preserve aliases rather than generating or rewriting any intelligence.
_FIELDS = (
    "title", "headline", "summary", "master_summary", "snippet", "summary_lead",
    "summary_points", "key_points", "ppt_summary", "description", "summary_format",
    "summarized_by", "article_intent", "link", "url", "canonical_link", "id",
    "article_id", "article_key", "share_id", "source", "src", "date", "published",
    "date_published", "time", "archive_date", "category", "topic", "region",
    "source_count", "importance_score", "score", "signal_score", "importance",
    "conf", "keywords", "keywords_found", "search_score", "matched_terms",
    "archive_file", "search_scope", "image_url", "image", "thumbnail",
    "top_image", "media_url", "why_matters", "why_it_matters", "insight",
    "ai_opinion", "origin", "tone", "source_id", "source_family", "vertical", "verticals", "audiences",
    "cluster_id", "published_at", "first_seen", "region_basis",
)
_SOURCE_FIELDS = ("name", "source", "publisher", "title", "url", "link", "date", "published")


def project_archive_reader(article):
    result = {key: article.get(key) for key in _FIELDS if key in article}
    sources = article.get("sources") or article.get("source_list")
    if isinstance(sources, list):
        result["sources"] = [
            {key: source[key] for key in _SOURCE_FIELDS if key in source}
            if isinstance(source, dict) else source
            for source in sources if isinstance(source, (dict, str))
        ]
    # Version marker is explicit so older backends can still be used safely.
    # Full raw bodies, embeddings, and workflow/private fields remain excluded.
    result["reader_ready"] = True
    return result
