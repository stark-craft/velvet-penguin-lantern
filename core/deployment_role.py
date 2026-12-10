"""Explicit opt-in scheduler-only role. Legacy/full deployments are unchanged."""
import os

_worker_entry = False


def deployment_role():
    role = os.environ.get("TECHAXIS_DEPLOYMENT_ROLE", "full").strip().lower()
    if role not in {"full", "scheduler_worker"}:
        raise RuntimeError("Unsupported TECHAXIS_DEPLOYMENT_ROLE")
    return role


def authorize_worker_entry():
    """Process-local marker set only by the dedicated, validated launcher."""
    global _worker_entry
    if deployment_role() != "scheduler_worker":
        raise RuntimeError("Worker entry requires scheduler_worker role")
    _worker_entry = True


def require_worker_entry():
    if deployment_role() == "scheduler_worker" and not _worker_entry:
        raise RuntimeError("Use START_SCHEDULER.bat / news_scrapper.scheduler_worker; HTTP startup is disabled")
