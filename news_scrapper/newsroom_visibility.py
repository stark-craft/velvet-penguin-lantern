"""Read-time visibility for newly added Samsung country/regional newsrooms.

Keep the shared archive intact for Samsung News and engagement resolution.
Only general-purpose readers use this filter. A mixed cluster containing a
restricted source is also withheld from those readers, since its merged
summary may include that source's regional-language content.
"""
from urllib.parse import urlsplit

_REGIONAL_NAMES = frozenset(["samsung india newsroom (hindi)","samsung newsroom argentina","samsung newsroom australia","samsung newsroom austria","samsung newsroom belgium","samsung newsroom belgium (french)","samsung newsroom brazil","samsung newsroom canada","samsung newsroom canada (french)","samsung newsroom chile","samsung newsroom colombia","samsung newsroom czech republic","samsung newsroom france","samsung newsroom germany","samsung newsroom indonesia","samsung newsroom italy","samsung newsroom japan","samsung newsroom kazakhstan (kazakh)","samsung newsroom kazakhstan (russian)","samsung newsroom korea","samsung newsroom latin america","samsung newsroom malaysia","samsung newsroom mexico","samsung newsroom middle east & north africa","samsung newsroom netherlands","samsung newsroom norway","samsung newsroom peru","samsung newsroom philippines","samsung newsroom poland","samsung newsroom romania","samsung newsroom russia","samsung newsroom singapore","samsung newsroom south africa","samsung newsroom spain","samsung newsroom sweden","samsung newsroom switzerland (french)","samsung newsroom switzerland (german)","samsung newsroom taiwan","samsung newsroom thailand","samsung newsroom türkiye","samsung newsroom ukraine","samsung newsroom united kingdom","samsung newsroom united states","samsung newsroom uzbekistan","samsung newsroom vietnam"])
_REGIONAL_SLUGS = frozenset(["ar","at","au","be","be_fr","bharat","br","ca","ca_fr","ch","ch_fr","cl","co","cz","de","es","fr","id","it","jp","kr","kz_kz","kz_ru","latin","mena","mx","my","nl","no","pe","ph","pl","ro","ru","se","sg","th","tr","tw","ua","uk","us","uz_uz","vn","za"])
_REGIONAL_IDS = frozenset(["samsung-newsroom-ar","samsung-newsroom-at","samsung-newsroom-au","samsung-newsroom-be","samsung-newsroom-be-fr","samsung-newsroom-bharat","samsung-newsroom-br","samsung-newsroom-ca","samsung-newsroom-ca-fr","samsung-newsroom-ch","samsung-newsroom-ch-fr","samsung-newsroom-cl","samsung-newsroom-co","samsung-newsroom-cz","samsung-newsroom-de","samsung-newsroom-es","samsung-newsroom-fr","samsung-newsroom-id","samsung-newsroom-it","samsung-newsroom-jp","samsung-newsroom-kr","samsung-newsroom-kz-kz","samsung-newsroom-kz-ru","samsung-newsroom-latin","samsung-newsroom-mena","samsung-newsroom-mx","samsung-newsroom-my","samsung-newsroom-nl","samsung-newsroom-no","samsung-newsroom-pe","samsung-newsroom-ph","samsung-newsroom-pl","samsung-newsroom-ro","samsung-newsroom-ru","samsung-newsroom-se","samsung-newsroom-sg","samsung-newsroom-th","samsung-newsroom-tr","samsung-newsroom-tw","samsung-newsroom-ua","samsung-newsroom-uk","samsung-newsroom-us","samsung-newsroom-uz-uz","samsung-newsroom-vn","samsung-newsroom-za"])


def _text(value):
    return str(value or "").strip().casefold()


def _regional_url(value):
    try:
        parsed = urlsplit(str(value or "").strip())
        return (
            parsed.hostname == "news.samsung.com"
            and parsed.path.strip("/").split("/", 1)[0].casefold() in _REGIONAL_SLUGS
        )
    except (TypeError, ValueError):
        return False


def _regional_source(article):
    if not isinstance(article, dict):
        return False
    if any(_text(article.get(key)) in _REGIONAL_IDS for key in ("source_id", "id")):
        return True
    if any(_text(article.get(key)) in _REGIONAL_NAMES for key in (
        "source", "src", "publisher", "site_name", "source_name", "name",
    )):
        return True
    if any(_regional_url(article.get(key)) for key in ("link", "url", "canonical_link")):
        return True
    if article.get("samsung_official_newsroom") is True:
        kind = _text(article.get("newsroom_type"))
        if kind == "regional":
            return True
        if kind == "country":
            country = _text(article.get("newsroom_country"))
            # Preserve the original English India edition. Bharat is a new
            # source and is caught by its explicit ID, name or URL above.
            return country != "in" or _text(article.get("newsroom_language")) not in ("", "en")
    return False


def is_regional_newsroom_only(article):
    if not isinstance(article, dict):
        return False
    if _regional_source(article):
        return True
    ids = article.get("source_ids") or []
    if isinstance(ids, str):
        ids = [ids]
    if any(_text(value) in _REGIONAL_IDS for value in ids):
        return True
    for field in ("sources", "source_list"):
        sources = article.get(field) or []
        if isinstance(sources, (str, dict)):
            sources = [sources]
        for source in sources:
            if isinstance(source, dict):
                if _regional_source(source):
                    return True
            elif _text(source) in _REGIONAL_NAMES or _regional_url(source):
                return True
    return False


def general_news_items(articles):
    """Filter without mutating articles or their retained archive."""
    return [article for article in (articles or []) if not is_regional_newsroom_only(article)]
