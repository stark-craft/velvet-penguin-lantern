"""Shared article eligibility; IDs are lookup keys, never access credentials."""
import re
from news_scrapper.newsroom_visibility import is_regional_newsroom_only

SHARE_ID = re.compile(r"[0-9a-f]{32}\Z")
ENTITLED = {"all","technology","default","broadcast"}


def shared_workspace(article):
    if not isinstance(article,dict) or article.get("removed") or article.get("globally_removed"):
        return None
    audiences = article.get("audiences") or article.get("audience") or ["all"]
    if isinstance(audiences,str):
        audiences = [audiences]
    if not isinstance(audiences,(list,tuple,set)):
        return None
    if not ENTITLED.intersection(str(x).strip().casefold() for x in audiences):
        return None
    return "samsung-news" if is_regional_newsroom_only(article) else "all-news"
