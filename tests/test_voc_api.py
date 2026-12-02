import tempfile
import unittest
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from news_scrapper.voc_store import VocStore
from news_scrapper.voc_router import create_voc_router

class VocApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=VocStore(Path(self.tmp.name)/"voc.db")
        self.events=[]
        app=FastAPI()
        # Synthetic identity and capabilities only for isolated API tests.
        def require(request):
            if request.headers.get("x-role")!="review":
                raise HTTPException(403,detail="Requires voc.review")
        app.include_router(create_voc_router(self.store,principal=lambda r:r.headers.get("x-viewer"),
            require_review=require,label=lambda r,k:("","browser"),
            audit=lambda r,a,event_id=None:self.events.append((a,event_id))))
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.a={"x-viewer":"a"};self.b={"x-viewer":"b"};self.admin={"x-viewer":"r","x-role":"review"}
        self.payload={"subject":"Bug","message":"Example","request_id":"request-1234","rating":4}

    def test_access_and_private_response(self):
        self.assertEqual(self.client.post("/voc",json=self.payload).status_code,401)
        res=self.client.post("/voc",json=self.payload,headers=self.a)
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.headers["cache-control"],"no-store")
        rid=res.json()["receipt_id"]
        self.assertEqual(self.client.get("/voc/mine",headers=self.a).json()["total"],1)
        self.assertEqual(self.client.get("/voc/mine/"+rid,headers=self.b).status_code,404)
        self.assertEqual(self.client.get("/voc/review",headers={**self.a,"x-role":"analytics"}).status_code,403)
        self.assertEqual(self.client.post("/voc/"+rid+"/status",json={"status":"resolved"},headers=self.a).status_code,403)
        self.assertEqual(self.client.get("/voc/review",headers=self.admin).json()["total"],1)
        updated=self.client.post("/voc/"+rid+"/status",json={"status":"resolved","version":1,
          "internal_note":"Private","public_note":"Done"},headers=self.admin)
        self.assertEqual(updated.status_code,200)
        detail=self.client.get("/voc/mine/"+rid,headers=self.a).json()["item"]
        self.assertEqual(detail["status"],"resolved")
        self.assertNotIn("Private",str(detail))
        self.assertIn("Done",str(detail))

    def test_invalid_first_submission_is_400(self):
        result=self.client.post("/voc",json={"message":""},headers=self.a)
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.store.list(reviewer=True)["count"],0)

    def test_retry_audited_once(self):
        one=self.client.post("/voc",json=self.payload,headers=self.a).json()
        two=self.client.post("/voc",json=self.payload,headers=self.a).json()
        self.assertEqual(one["receipt_id"],two["receipt_id"])
        self.assertEqual(len(self.events),1)
        self.assertEqual(self.client.post("/voc",json={**self.payload,"message":"Changed"},headers=self.a).status_code,409)

if __name__=="__main__":unittest.main()
