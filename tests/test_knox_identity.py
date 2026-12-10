import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Request, Response
from news_scrapper.recommendation.knox_identity import (
    assertion_signature, knox_principal, normalize_knox_id, resolve_knox_id,
    validate_identity_config,
)
from news_scrapper.recommendation.identity import bind_viewer_request, resolve_viewer, issue_token
from news_scrapper.recommendation.preferences import ViewerRepository
from news_scrapper.access_control import service


SECRET = b"test-only-assertion-secret-32-bytes-minimum"
NOW = 1800000000


def request(peer="127.0.0.1", headers=None):
    return Request({"type":"http","method":"GET","path":"/viewer/profile",
                    "scheme":"http","server":("localhost",8000),"client":(peer,40000),
                    "query_string":b"", "headers":[(k.lower().encode(),v.encode())
                        for k,v in (headers or {}).items()]})


def signed(employee, stamp=NOW, **extra):
    timestamp=str(stamp)
    return {"x-techaxis-knox-id":employee,
            "x-techaxis-sso-timestamp":timestamp,
            "x-techaxis-sso-signature":assertion_signature(employee,timestamp,SECRET), **extra}


class KnoxIdentityTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ, {"TECHAXIS_IDENTITY_MODE":"sampark_sso",
            "TECHAXIS_SSO_ASSERTION_SECRET":SECRET.decode(), "TECHAXIS_ADMIN_KNOX_IDS":"",
            "NEWSSCRAPPER_ENV":"production"})
        env.start()
        self.addCleanup(env.stop)

    def test_identity_stable_across_networks_and_distinct_for_employees(self):
        first=resolve_knox_id(request("192.0.2.10",signed("A.B")),now=NOW)
        second=resolve_knox_id(request("192.0.2.20",signed("a.b")),now=NOW)
        self.assertEqual(knox_principal(first),knox_principal(second))
        self.assertNotEqual(knox_principal(first),knox_principal("ab"))
        self.assertNotEqual(knox_principal(first),knox_principal("b.b"))
        self.assertEqual(normalize_knox_id("A.B"),"a.b")

    def test_missing_forged_expired_and_mismatched_assertion_denied(self):
        forged=signed("a.b")
        forged["x-techaxis-knox-id"]="b.b"
        for headers in ({},{"x-techaxis-knox-id":"a.b"},
                        {"cookie":"techscout_viewer="+issue_token()},
                        forged,signed("a.b",NOW-61),
                        signed("a.b",**{"x-techaxis-knox-hint":"b.b"}),
                        signed("a.b",**{"x-techaxis-expected-principal":knox_principal("b.b")})):
            with self.subTest(headers=list(headers)), self.assertRaises(HTTPException) as result:
                resolve_knox_id(request(headers=headers),now=NOW)
            self.assertEqual(result.exception.status_code,401)

    def test_development_identity_local_only_and_no_cookie(self):
        with patch.dict(os.environ,{"TECHAXIS_IDENTITY_MODE":"knox_development",
                                    "NEWSSCRAPPER_ENV":"development","TECHAXIS_DEV_KNOX_ID":"A.B"}):
            validate_identity_config()
            response=Response()
            key,created=resolve_viewer(request(headers={"x-techaxis-knox-id":"b.b"}),response)
            self.assertEqual(key,knox_principal("a.b"))
            self.assertFalse(created)
            self.assertNotIn("set-cookie",response.headers)
            with self.assertRaises(HTTPException):
                bind_viewer_request(request("192.0.2.20"))
            with patch.dict(os.environ,{"NEWSSCRAPPER_ENV":"production"}):
                with self.assertRaises(RuntimeError):
                    validate_identity_config()

    def test_venture_viewer_key_resolves_knox_without_legacy_migration(self):
        from importlib import import_module
        venture = import_module("venture_lens.router")
        with patch.dict(os.environ, {"TECHAXIS_IDENTITY_MODE": "knox_development",
                                     "NEWSSCRAPPER_ENV": "development",
                                     "TECHAXIS_DEV_KNOX_ID": "a.b"}):
            with patch.object(venture, "_migrate_legacy_venture_viewer",
                              side_effect=AssertionError("Legacy migration in Knox mode")):
                self.assertEqual(venture._viewer_key(request()), knox_principal("a.b"))
                with patch.dict(os.environ, {"TECHAXIS_DEV_KNOX_ID": "b.b"}):
                    self.assertEqual(venture._viewer_key(request()), knox_principal("b.b"))
                with self.assertRaises(HTTPException):
                    venture._viewer_key(request("192.0.2.20"))

    def test_venture_viewer_key_requires_verified_sso(self):
        from importlib import import_module
        venture = import_module("venture_lens.router")
        with patch("news_scrapper.recommendation.knox_identity.time.time", return_value=NOW):
            with patch.object(venture, "_migrate_legacy_venture_viewer",
                              side_effect=AssertionError("Legacy migration in Knox mode")):
                self.assertEqual(venture._viewer_key(request("192.0.2.20", signed("a.b"))),
                                 knox_principal("a.b"))
                with self.assertRaises(HTTPException) as denied:
                    venture._viewer_key(request(headers={"x-techaxis-knox-id": "a.b"}))
                self.assertEqual(denied.exception.status_code, 401)

    def test_knox_permissions_never_include_ip_or_role_grants(self):
        with patch.dict(os.environ,{"TECHAXIS_IDENTITY_MODE":"knox_development",
                 "NEWSSCRAPPER_ENV":"development","TECHAXIS_DEV_KNOX_ID":"a.b",
                 "FULL_ACCESS_ALLOWED_IPS":"127.0.0.1","TECHAXIS_ADMIN_KNOX_IDS":"b.b"}):
            with patch.object(service,"dynamic_capabilities",return_value={"voc.review"}), \
                 patch.object(service,"network_capabilities",side_effect=AssertionError("IP bypass")), \
                 patch.object(service,"bootstrap_capabilities_for_ip",side_effect=AssertionError("IP bootstrap")):
                self.assertEqual(service.effective_capabilities(request()),{"voc.review"})
                self.assertEqual(service.knox_capabilities(knox_principal("b.b")),set(service.ALL_CAPABILITIES))
                self.assertEqual(service.knox_capabilities("old-ip-key"),set())
                with self.assertRaises(HTTPException):
                    service.create_privileged_session(request(),Response(),{"access.manage"},role="executive")

    def test_preference_buckets_do_not_merge(self):
        with tempfile.TemporaryDirectory() as root:
            repo=ViewerRepository(Path(root))
            a,b=knox_principal("a.b"),knox_principal("ab")
            repo.update_preferences(a,{"topics":["ai_models"]})
            self.assertIn("ai_models",repo.read(a)["preferences"]["topics"])
            self.assertNotIn("ai_models",repo.read(b)["preferences"]["topics"])
            self.assertNotIn("ai_models",repo.read("legacy-browser-key")["preferences"]["topics"])


if __name__ == "__main__":
    unittest.main()
