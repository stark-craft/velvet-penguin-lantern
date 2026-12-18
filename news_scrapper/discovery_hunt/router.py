"""Authenticated, narrowly scoped API under the existing /viewer gateway."""
from fastapi import APIRouter, Body, HTTPException, Request, Response

from news_scrapper.recommendation.knox_identity import resolve_knox_id, knox_principal
from news_scrapper.article_sharing import SHARE_ID
from core.request_limits import REQUEST_LIMITER
from .service import configured_window, store_for, now_ms

router = APIRouter(prefix="/viewer/discovery-hunt", tags=["Discovery Hunt"])


def _context(request, response, *, mutation=False):
    response.headers["Cache-Control"] = "private, no-store"
    if mutation and request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site mutation denied.")
    window = configured_window()
    if not window or not window.active(now_ms()):
        return None, None
    employee = resolve_knox_id(request)
    REQUEST_LIMITER.check("discovery_hunt", knox_principal(employee), limit=180, window_seconds=60)
    return employee, window


def _unavailable():
    return {"available": False, "show_intro": False}


@router.get("")
def state(request: Request, response: Response):
    employee, window = _context(request, response)
    return store_for(window).state(employee, window) if window else _unavailable()


@router.post("/open")
def offer(request: Request, response: Response):
    employee, window = _context(request, response, mutation=True)
    return store_for(window).offer(employee, window) if window else _unavailable()


@router.post("/action")
def action(request: Request, response: Response, payload: dict = Body(...)):
    employee, window = _context(request, response, mutation=True)
    if not window:
        return _unavailable()
    event = payload.get("action")
    if not isinstance(event, str):
        raise HTTPException(422, "Invalid discovery action.")
    store = store_for(window)
    if event in {"start", "skip", "quit"}:
        return store.transition(employee, window, event)
    if event in {"research_visited", "sri_d_visited"}:
        # These are UI navigation signals, not independent proofs of reading.
        return store.record(employee, window, event)
    if event == "knox_launch":
        share_id = payload.get("share_id")
        if not isinstance(share_id, str) or not SHARE_ID.fullmatch(share_id):
            raise HTTPException(422, "Invalid shared article.")
        current = store.state(employee, window)
        if current["status"] != "playing" or current["step"] != 3:
            return current
        # Reuse the established shared-article access policy. A real launch
        # request does not prove that Knox delivered the message.
        from news_scrapper.application import read_shared_article
        read_shared_article(request, Response(), share_id, workspace="all-news")
        return store.record(employee, window, event)
    # Preferences, feed and followed stories are backend-only action hooks.
    raise HTTPException(422, "Unknown discovery action.")


@router.post("/replay")
def replay(request: Request, response: Response):
    employee, window = _context(request, response, mutation=True)
    if not window or not window.preview:
        raise HTTPException(404, "Not Found")
    return store_for(window).replay(employee, window)


@router.get("/leaderboard")
def leaderboard(request: Request, response: Response):
    employee, window = _context(request, response)
    if not window:
        return {"available": False, "items": []}
    rows = store_for(window).leaderboard(employee, window)
    items = []
    for row in rows:
        rank = row['rank']
        label = f"Explorer {rank}"
        if window.preview and row["knox_id"].startswith("discovery.demo."):
            label = f"Demo Explorer {row['knox_id'].rsplit('.', 1)[-1]}"
        try:
            from news_scrapper.application import EMPLOYEE_DIRECTORY
            match = next((p for p in EMPLOYEE_DIRECTORY.search(row["knox_id"])
                          if p["id"].casefold() == row["knox_id"]), None)
            if match and match["name"].casefold() != row["knox_id"]:
                label = match["name"]
        except Exception:
            pass
        items.append({"rank": rank, "name": label, "duration_ms": row["duration_ms"],
                      "is_you": row["knox_id"] == employee})
    return {"available": True, "items": items}
