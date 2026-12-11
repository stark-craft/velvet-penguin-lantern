"""Isolated tests for the Knox boundary; no application/runtime data imports."""
import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Request

MODULE = Path(__file__).resolve().parents[1] / "news_scrapper/recommendation/knox_identity.py"
spec = importlib.util.spec_from_file_location("isolated_knox_identity", MODULE)
knox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(knox)

GATEWAY = "192.0.2.69"
OTHER = "192.0.2.10"
SECRET = "fixture-only-assertion-secret-at-least-32-bytes"
NOW = 1800000000


def request(peer=GATEWAY, headers=()):
    return Request({
        "type": "http", "method": "GET", "path": "/viewer/profile",
        "scheme": "http", "server": ("localhost", 8000),
        "client": (peer, 12345) if peer is not None else None,
        "query_string": b"", "headers": [
            (key.lower().encode("ascii"), value.encode("ascii"))
            for key, value in headers
        ],
    })


def header(employee="Test.Employee"):
    return [("X-TechAXis-Knox-ID", employee)]


class TrustedGatewayTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            "NEWSSCRAPPER_ENV": "production",
            "TECHAXIS_IDENTITY_MODE": "sampark_sso",
            "TECHAXIS_SSO_AUTH_METHOD": "trusted_gateway",
            "TECHAXIS_SSO_TRUSTED_GATEWAY_IPS": GATEWAY,
            "TECHAXIS_SSO_ASSERTION_SECRET": "",
            "TECHAXIS_ADMIN_KNOX_IDS": "",
            "TECHAXIS_DEV_KNOX_ID": "",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def denied(self, peer, headers):
        with self.assertRaises(HTTPException) as caught:
            knox.resolve_knox_id(request(peer, headers), now=NOW)
        self.assertEqual(caught.exception.status_code, 401)

    def test_single_header_no_secret_timestamp_or_signature(self):
        knox.validate_identity_config()
        self.assertEqual(knox.identity_mode(), "sampark_sso")
        self.assertEqual(knox.resolve_knox_id(request(headers=header())), "test.employee")

    def test_employee_principal_stability_and_isolation(self):
        a = knox.resolve_knox_id(request(headers=header("A.B")))
        b = knox.resolve_knox_id(request(headers=header("a.b")))
        c = knox.resolve_knox_id(request(headers=header("a.c")))
        self.assertEqual(knox.knox_principal(a), knox.knox_principal(b))
        self.assertNotEqual(knox.knox_principal(a), knox.knox_principal(c))

    def test_untrusted_direct_peer_and_forwarding_spoof_denied(self):
        for peer in (OTHER, "127.0.0.1", None):
            with self.subTest(peer=peer):
                self.denied(peer, header() + [
                    ("X-Forwarded-For", GATEWAY),
                    ("X-Real-IP", GATEWAY),
                    ("Forwarded", "for=" + GATEWAY),
                ])

    def test_missing_malformed_duplicate_and_hint_only_denied(self):
        for headers in (
            [], header(""), header("a b"), header("a,b"), header("a/b"),
            header("a.b") + header("b.b"), header("a.b") + header("a.b"),
            [("X-TechAXis-Knox-Hint", "a.b")],
            [("Cookie", "techscout_viewer=legacy")],
        ):
            with self.subTest(headers=headers):
                self.denied(GATEWAY, headers)

    def test_frontend_hint_and_document_binding_remain_checks(self):
        h = header("a.b")
        good = h + [("X-TechAXis-Knox-Hint", "A.B"),
                    ("X-TechAXis-Expected-Principal", knox.knox_principal("a.b"))]
        self.assertEqual(knox.resolve_knox_id(request(headers=good)), "a.b")
        self.denied(GATEWAY, h + [("X-TechAXis-Knox-Hint", "b.b")])
        self.denied(GATEWAY, h + [("X-TechAXis-Expected-Principal", knox.knox_principal("b.b"))])

    def test_gateway_allowlist_fail_closed(self):
        for bad in ("", "*", "0.0.0.0", "::", "127.0.0.1", "::1",
                    "::ffff:127.0.0.1", "192.0.2.0/24", "gateway.local", GATEWAY + ","):
            with self.subTest(bad=bad), patch.dict(os.environ, {
                "TECHAXIS_SSO_TRUSTED_GATEWAY_IPS": bad,
            }):
                with self.assertRaises(RuntimeError):
                    knox.validate_identity_config()
                self.denied(GATEWAY, header())

    def test_multiple_exact_gateway_addresses(self):
        with patch.dict(os.environ, {"TECHAXIS_SSO_TRUSTED_GATEWAY_IPS": GATEWAY + ", 192.0.2.70"}):
            knox.validate_identity_config()
            self.assertEqual(knox.resolve_knox_id(request("192.0.2.70", header())), "test.employee")
            self.denied(OTHER, header())

    def test_unknown_auth_method_fails_closed(self):
        with patch.dict(os.environ, {"TECHAXIS_SSO_AUTH_METHOD": "typo"}):
            with self.assertRaises(RuntimeError):
                knox.validate_identity_config()
            self.denied(GATEWAY, header())

    def test_signed_assertion_default_and_no_header_only_fallback(self):
        os.environ.pop("TECHAXIS_SSO_AUTH_METHOD")
        with patch.dict(os.environ, {"TECHAXIS_SSO_ASSERTION_SECRET": SECRET}):
            knox.validate_identity_config()
            stamp = str(NOW)
            sig = knox.assertion_signature("a.b", stamp, SECRET.encode())
            headers = header("a.b") + [
                ("X-TechAXis-SSO-Timestamp", stamp),
                ("X-TechAXis-SSO-Signature", sig),
            ]
            self.assertEqual(knox.resolve_knox_id(request(OTHER, headers), now=NOW), "a.b")
            self.denied(GATEWAY, header("a.b"))
            with self.assertRaises(HTTPException):
                knox.resolve_knox_id(request(OTHER, headers), now=NOW + 61)
            self.denied(OTHER, header("b.b") + headers[1:])

    def test_legacy_and_local_dev_unchanged(self):
        with patch.dict(os.environ, {"TECHAXIS_IDENTITY_MODE": "legacy"}):
            knox.validate_identity_config()
            self.assertFalse(knox.knox_enabled())
        with patch.dict(os.environ, {
            "TECHAXIS_IDENTITY_MODE": "knox_development",
            "NEWSSCRAPPER_ENV": "development",
            "TECHAXIS_DEV_KNOX_ID": "A.B",
        }):
            knox.validate_identity_config()
            self.assertEqual(knox.resolve_knox_id(request("127.0.0.1", header("b.b"))), "a.b")
            self.denied(GATEWAY, header())


if __name__ == "__main__":
    unittest.main()
