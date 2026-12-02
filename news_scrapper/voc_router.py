"""VOC API factory: signed-browser ownership and explicit reviewer capability."""
from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Query, Request, Response
from .voc_store import Conflict, owner_hash, sqlite3

STORAGE_ERRORS = (OSError, RuntimeError) + ((sqlite3.Error,) if sqlite3 is not None else ())
INITIALIZATION_ERRORS = (ValueError,) + STORAGE_ERRORS


def create_voc_router(store, *, principal, require_review, label, audit, rate_limit=None):
    router=APIRouter(prefix="/voc",tags=["VOC"])
    def call(operation):
        try:
            store.initialize()
        except INITIALIZATION_ERRORS as error:
            print("[VOC] Store initialization failed: "+type(error).__name__,flush=True)
            raise HTTPException(503,detail="Feedback storage is temporarily unavailable.") from error
        try:
            return operation()
        except Conflict as error:
            raise HTTPException(409,detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(400,detail=str(error)) from error
        except LookupError as error:
            raise HTTPException(404,detail="Feedback not found.") from error
        except STORAGE_ERRORS as error:
            print("[VOC] Store operation failed: "+type(error).__name__,flush=True)
            raise HTTPException(503,detail="Feedback storage is temporarily unavailable.") from error

    def identity(request):
        key=principal(request)
        if not key:
            raise HTTPException(401,detail="A signed browser identity is required. Refresh the page.")
        return key

    def log(request,action,event_id=None):
        try:
            audit(request,action,event_id=event_id)
        except Exception as error:
            print("[VOC] Analytics write failed: "+type(error).__name__,flush=True)

    def private(response):
        response.headers["Cache-Control"]="no-store"

    @router.post("")
    def submit(request:Request,response:Response,payload:dict=Body(...)):
        private(response)
        key=identity(request)
        if rate_limit:
            rate_limit(request,key)
        name,source=label(request,key)
        item,created=call(lambda:store.submit(key,payload,name,source))
        if created:
            log(request,"voc_feedback",item["id"])
        return {"status":"success","message":"Feedback saved","item":item,"receipt_id":item["id"],"created":created}

    @router.get("/mine")
    def mine(request:Request,response:Response,status:str=Query("",max_length=32),
             category:str=Query("",max_length=40),q:str=Query("",max_length=200),
             limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0,le=1000000)):
        private(response)
        key=identity(request)
        return call(lambda:store.list(key,status=status,category=category,q=q,limit=limit,offset=offset))

    @router.get("/mine/{feedback_id}")
    def mine_detail(feedback_id:str,request:Request,response:Response):
        private(response)
        key=identity(request)
        return {"status":"success","item":call(lambda:store.detail(feedback_id,key))}

    @router.get("/review")
    def review(request:Request,response:Response,status:str=Query("",max_length=32),
               category:str=Query("",max_length=40),priority:str=Query("",max_length=24),
               kind:str=Query("",max_length=24),q:str=Query("",max_length=200),
               limit:int=Query(30,ge=1,le=100),offset:int=Query(0,ge=0,le=1000000)):
        require_review(request)
        private(response)
        return call(lambda:store.list(reviewer=True,status=status,category=category,priority=priority,
                                      kind=kind,q=q,limit=limit,offset=offset))

    @router.get("/review/{feedback_id}")
    def review_detail(feedback_id:str,request:Request,response:Response):
        require_review(request)
        private(response)
        return {"status":"success","item":call(lambda:store.detail(feedback_id,reviewer=True))}

    @router.post("/{feedback_id}/status")
    def review_update(feedback_id:str,request:Request,response:Response,payload:dict=Body(...)):
        require_review(request)
        private(response)
        key=identity(request)
        item,changed,status_changed=call(lambda:store.update(feedback_id,payload,"Reviewer "+owner_hash(key)[:12]))
        if changed:
            log(request,"voc_status_"+item["status"] if status_changed else "voc_review_update",
                item["id"]+":"+str(item["version"]))
        return {"status":"success","item":item,"changed":changed}

    return router
