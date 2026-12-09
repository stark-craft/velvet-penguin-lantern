"""Knox identity boundary. A browser-provided ID is never a credential.

Sampark's trusted server/gateway must authenticate the employee and inject
a short-lived assertion on every upstream request. The signing secret is
server-only; never include it in the SPA, a VITE variable, or a URL.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import re
import time

from fastapi import HTTPException, Request

MODES = {"legacy", "knox_development", "sampark_sso"}
KNOX_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", re.ASCII)
PRINCIPAL_PATTERN = re.compile(r"knox[0-9a-f]{64}", re.ASCII)


def identity_mode() -> str:
    # Existing deployments stay unchanged until explicitly cut over.
    mode = os.environ.get("TECHAXIS_IDENTITY_MODE", "legacy").strip().lower()
    if mode not in MODES:
        raise RuntimeError("Invalid TECHAXIS_IDENTITY_MODE")
    return mode


def knox_enabled() -> bool:
    return identity_mode() != "legacy"


def normalize_knox_id(value: str) -> str:
    value = str(value or "").strip()
    if not KNOX_PATTERN.fullmatch(value):
        raise ValueError("Enter a valid Knox ID.")
    return value.lower()


def knox_principal(value: str) -> str:
    # Alphanumeric, stable, collision-resistant, compatible with the existing
    # preference repository's filename sanitizer. Separate namespace from IP
    # hashes and browser cookie identities. Never key files by raw employee ID.
    return "knox" + hashlib.sha256(normalize_knox_id(value).encode("ascii")).hexdigest()


def is_knox_principal(value: str) -> bool:
    return bool(PRINCIPAL_PATTERN.fullmatch(str(value or "")))


def configured_admin_ids() -> set[str]:
    return {normalize_knox_id(part) for part in os.environ.get(
        "TECHAXIS_ADMIN_KNOX_IDS", "").split(",") if part.strip()}


def _secret() -> bytes:
    return os.environ.get("TECHAXIS_SSO_ASSERTION_SECRET", "").encode("utf-8")


def validate_identity_config() -> None:
    mode = identity_mode()
    if mode == "legacy":
        return
    configured_admin_ids()
    if mode == "knox_development":
        if os.environ.get("NEWSSCRAPPER_ENV", "development").strip().lower() != "development":
            raise RuntimeError("Knox development identity is forbidden outside NEWSSCRAPPER_ENV=development")
        normalize_knox_id(os.environ.get("TECHAXIS_DEV_KNOX_ID", ""))
    elif len(_secret()) < 32:
        raise RuntimeError("TECHAXIS_SSO_ASSERTION_SECRET must be at least 32 bytes")


def _single_header(request: Request, name: str) -> str:
    values = request.headers.getlist(name)
    if len(values) != 1:
        return ""
    return values[0]


def assertion_signature(knox_id: str, timestamp: str, secret: bytes) -> str:
    message = "techaxis-sso-v1\n" + normalize_knox_id(knox_id) + "\n" + timestamp
    return hmac.new(secret, message.encode("ascii"), hashlib.sha256).hexdigest()


def _verify_document_binding(request: Request, employee: str) -> str:
    expected = request.headers.getlist("x-techaxis-expected-principal")
    if expected and (len(expected) != 1 or expected[0] != knox_principal(employee)):
        raise HTTPException(401, "Employee session changed. Reopen TechAXis.")
    return employee


def resolve_knox_id(request: Request, *, now: float | None = None) -> str:
    mode = identity_mode()
    if mode == "knox_development":
        try:
            validate_identity_config()
            peer = ipaddress.ip_address(request.client.host if request.client else "")
            if not peer.is_loopback:
                raise ValueError("not loopback")
            return _verify_document_binding(request, normalize_knox_id(os.environ.get("TECHAXIS_DEV_KNOX_ID", "")))
        except (ValueError, RuntimeError):
            raise HTTPException(401, "Knox development identity is only available locally.")
    if mode != "sampark_sso":
        raise HTTPException(401, "Knox authentication is not configured.")
    # Never accept a raw header, cookie, query parameter, JSON identity, or
    # frontend hint as authentication. Gateway strips client-supplied headers.
    raw_id = _single_header(request, "x-techaxis-knox-id")
    timestamp = _single_header(request, "x-techaxis-sso-timestamp")
    signature = _single_header(request, "x-techaxis-sso-signature")
    secret = _secret()
    try:
        employee = normalize_knox_id(raw_id)
        if len(secret) < 32 or not re.fullmatch(r"[0-9]{10}", timestamp):
            raise ValueError("missing assertion")
        if abs((time.time() if now is None else now) - int(timestamp)) > 60:
            raise ValueError("expired assertion")
        if not re.fullmatch(r"[0-9a-f]{64}", signature):
            raise ValueError("invalid signature")
        if not hmac.compare_digest(signature, assertion_signature(employee, timestamp, secret)):
            raise ValueError("invalid assertion")
        hints = request.headers.getlist("x-techaxis-knox-hint")
        if hints and (len(hints) != 1 or normalize_knox_id(hints[0]) != employee):
            raise ValueError("frontend identity mismatch")
    except (ValueError, UnicodeError):
        raise HTTPException(401, "Verified Sampark SSO identity is required.")
    return _verify_document_binding(request, employee)
