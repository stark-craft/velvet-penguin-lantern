import json
import tempfile
import unittest
from pathlib import Path
from news_scrapper.voc_store import VocStore, Conflict, owner_hash

class VocStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.store=VocStore(self.root/"voc.db",self.root/"voc_feedback.json")

    def payload(self,**overrides):
        return {"subject":"Search issue","message":"Search results were slow","category":"search",
                "kind":"bug","rating":3,"request_id":"request-1234",**overrides}

    def test_submit_retry_and_restart(self):
        item,created=self.store.submit("a",self.payload())
        self.assertTrue(created)
        again,created=self.store.submit("a",self.payload())
        self.assertFalse(created)
        self.assertEqual(item["id"],again["id"])
        with self.assertRaises(Conflict):
            self.store.submit("a",self.payload(message="different"))
        reopened=VocStore(self.root/"voc.db",self.root/"voc_feedback.json")
        self.assertEqual(reopened.detail(item["id"],"a")["message"],self.payload()["message"])

    def test_owner_privacy_and_reviewer(self):
        item,_=self.store.submit("a",self.payload(),"Self label","self_reported")
        self.store.submit("b",self.payload())
        self.assertEqual(self.store.list("a")["count"],1)
        self.assertEqual(self.store.list(reviewer=True)["count"],2)
        with self.assertRaises(LookupError):
            self.store.detail(item["id"],"b")
        self.assertNotIn("owner_key",self.store.detail(item["id"],reviewer=True))
        self.assertNotIn("viewer_name",self.store.detail(item["id"],"a"))

    def test_review_workflow_and_private_notes(self):
        item,_=self.store.submit("a",self.payload())
        updated,changed,status_changed=self.store.update(item["id"],{"version":1,"status":"in_progress",
          "priority":"high","assignee":"UI team","public_note":"Investigating","internal_note":"Private note"},"reviewer")
        self.assertTrue(changed and status_changed)
        self.assertEqual(updated["version"],2)
        with self.assertRaises(Conflict):
            self.store.update(item["id"],{"version":1,"status":"resolved"},"reviewer")
        self.store.update(item["id"],{"version":2,"status":"resolved","public_note":"Fixed"},"reviewer")
        mine=self.store.detail(item["id"],"a")
        self.assertEqual(mine["status"],"resolved")
        self.assertNotIn("Private note",str(mine))
        self.assertNotIn("UI team",str(mine))
        self.assertIn("Fixed",str(mine))
        self.assertIn("Private note",str(self.store.detail(item["id"],reviewer=True)))

    def test_migration_preserves_and_is_idempotent(self):
        old=[{"id":"legacy-1","message":"Previous feedback","status":"acknowledged",
              "viewer_pseudonym":owner_hash("a")[:16],"timestamp":"2026-01-01T12:00:00+00:00"},
             {"id":"legacy-2","message":"Unlinked record","viewer_name":"Unverified name","rating":5}]
        source=self.root/"voc_feedback.json"
        source.write_text(json.dumps(old),encoding="utf-8")
        original=source.read_bytes()
        self.assertEqual(self.store.initialize(),2)
        self.assertEqual(self.store.list("a")["count"],1)
        self.assertEqual(self.store.list("b")["count"],0)
        self.assertEqual(self.store.list(reviewer=True)["count"],2)
        self.assertEqual(VocStore(self.root/"voc.db",source).initialize(),0)
        self.assertEqual(source.read_bytes(),original)
        self.assertEqual(self.store.detail("legacy-1","a")["status"],"acknowledged")

    def test_long_legacy_message_preserved_in_details(self):
        message="x"*2500
        source=self.root/"voc_feedback.json"
        source.write_text(json.dumps([{"id":"old","message":message}]),encoding="utf-8")
        self.store.initialize()
        self.assertEqual(self.store.detail("old",reviewer=True)["message"],message)
        self.assertEqual(len(self.store.list(reviewer=True)["items"][0]["message"]),500)

    def test_bad_migration_fails_without_marking_complete(self):
        source=self.root/"voc_feedback.json"
        source.write_text("{broken",encoding="utf-8")
        with self.assertRaises(ValueError):self.store.initialize()
        self.assertFalse(self.store.ready)
        source.write_text("[]",encoding="utf-8")
        self.assertEqual(self.store.initialize(),0)

    def test_paging_search_counts_and_no_500_cap(self):
        for i in range(505):
            self.store.submit("a",self.payload(request_id="request-"+str(i).zfill(5),subject="100% search" if i==0 else "Other"))
        result=self.store.list(reviewer=True,limit=10,offset=500)
        self.assertEqual(result["total"],505)
        self.assertEqual(len(result["items"]),5)
        self.assertEqual(self.store.list(reviewer=True,q="100%")["count"],1)
        self.assertEqual(self.store.list(reviewer=True,q="%")["count"],1)
        self.assertEqual(self.store.list(reviewer=True,status="resolved")["count"],0)

    def test_validation_and_noop(self):
        for p in (self.payload(message=" "),self.payload(rating=6),self.payload(subject="x"*121)):
            with self.assertRaises(ValueError):self.store.submit("a",p)
        item,_=self.store.submit("a",self.payload())
        with self.assertRaises(ValueError):self.store.update(item["id"],{"status":"unknown"},"r")
        _,changed,_=self.store.update(item["id"],{"status":"open","version":1},"r")
        self.assertFalse(changed)

if __name__=="__main__":unittest.main()
