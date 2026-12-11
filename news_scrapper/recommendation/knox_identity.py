"""Knox identity boundary. A browser-provided ID is never a credential.

Sampark's trusted server/gateway must authenticate the employee and inject
either a short-lived signed assertion or a trusted gateway identity header.
Header-only mode requires a private, authenticated gateway hop and a real
socket peer allowlist; browser-provided identity is never a credential.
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
SSO_AUTH_METHODS = {"signed_assertion", "trusted_gateway"}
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


def sso_auth_method() -> str:
    # Preserve the existing signed contract unless explicitly opted in.
    method = os.environ.get("TECHAXIS_SSO_AUTH_METHOD", "signed_assertion").strip().lower()
    if method not in SSO_AUTH_METHODS:
        raise RuntimeError("Invalid TECHAXIS_SSO_AUTH_METHOD")
    return method


def _peer_address(value: str):
    if "%" in value:
        raise ValueError("Scoped addresses are not supported")
    address = ipaddress.ip_address(value)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        return address.ipv4_mapped
    return address


def trusted_gateway_ips() -> frozenset:
    raw = os.environ.get("TECHAXIS_SSO_TRUSTED_GATEWAY_IPS", "").strip()
    try:
        values = raw.split(",")
        addresses = frozenset(_peer_address(value.strip()) for value in values)
        if not addresses or any(
            address.is_loopback or address.is_unspecified or address.is_multicast
            or address.is_link_local or str(address) == "255.255.255.255"
            for address in addresses
        ):
            raise ValueError("Invalid gateway address")
    except ValueError as exc:
        raise RuntimeError(
            "TECHAXIS_SSO_TRUSTED_GATEWAY_IPS must list exact, non-loopback gateway IPs"
        ) from exc
    return addresses


def _verify_gateway_peer(request: Request) -> None:
    # Deployment MUST use Uvicorn --no-proxy-headers: request.client must
    # be the immediate TCP peer, not a value rewritten from X-Forwarded-For.
    # Never resolve an employee or the trusted peer from forwarding headers.
    peer = _peer_address(request.client.host if request.client else "")
    if peer not in trusted_gateway_ips():
        raise ValueError("untrusted gateway peer")


def validate_identity_config() -> None:
    mode = identity_mode()
    if mode == "legacy":
        return
    configured_admin_ids()
    if mode == "knox_development":
        if os.environ.get("NEWSSCRAPPER_ENV", "development").strip().lower() != "development":
            raise RuntimeError("Knox development identity is forbidden outside NEWSSCRAPPER_ENV=development")
        normalize_knox_id(os.environ.get("TECHAXIS_DEV_KNOX_ID", ""))
    elif sso_auth_method() == "trusted_gateway":
        trusted_gateway_ips()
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
    # Never accept a browser-provided Knox ID, cookie, query parameter, JSON
    # identity or frontend hint as authentication. In both methods the gateway
    # must authenticate the employee and replace client-supplied identity headers.
    raw_id = _single_header(request, "x-techaxis-knox-id")
    try:
        employee = normalize_knox_id(raw_id)
        if sso_auth_method() == "trusted_gateway":
            _verify_gateway_peer(request)
        else:
            timestamp = _single_header(request, "x-techaxis-sso-timestamp")
            signature = _single_header(request, "x-techaxis-sso-signature")
            secret = _secret()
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
    except (ValueError, UnicodeError, RuntimeError):
        raise HTTPException(401, "Verified Sampark SSO identity is required.")
    return _verify_document_binding(request, employee)
