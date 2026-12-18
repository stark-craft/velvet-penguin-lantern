from fastapi import FastAPI, Query, HTTPException, Body, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from contextlib import asynccontextmanager
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
# --- PPTX IMPORTS ---
from pptx import Presentation
from pptx.util import Pt, Inches
from pptx.dml.color import RGBColor
from pptx.enum.shapes import PP_PLACEHOLDER
# --- DOCX IMPORTS ---
from docx import Document
from docx.shared import Pt as DocxPt, Inches as DocxInches, RGBColor as DocxRGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
# --- EXCEL IMPORTS ---
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
# --- IMAGE & AI IMPORTS ---
from PIL import Image, ImageOps
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from typing import List, Optional
import subprocess
import os
import json
import sys
import datetime
import time
import glob
import pandas as pd
import io
import requests
import queue
from news_scrapper import learner
import re
import pickle
import numpy as np
import threading
import secrets
import platform
import hashlib
import warnings
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from newspaper import Article
from fastapi import BackgroundTasks
from concurrent.futures import ThreadPoolExecutor
from threading import Semaphore
from core.secure_http import tls_verify
from core.request_limits import REQUEST_LIMITER
from core.network_safety import assert_public_http_url, canonical_public_http_url
from core.storage import JsonStore
from news_scrapper.scheduler_runtime import (
    CycleGate, next_deadline, startup_deadline, timestamp, format_scheduler_ist,
    needs_training, ordered_parallel_map, ordered_prefetch, atomic_publish,
)
from news_scrapper.runtime_safety import (
    SchedulerOwnership,
    enforce_single_worker_configuration,
    sweep_orphan_runtime_files,
)
from news_scrapper.personalization import PersonalizationService
from news_scrapper.activity_store import ActivityStore, CLIENT_ACTIVITY
from news_scrapper.intelligence_store import (
    IntelligenceStore, BriefingPublicationRejected, validate_scheduler_publication,
)
from news_scrapper.briefing_repository import BriefingRepository
from news_scrapper.employee_directory import EmployeeDirectory
from news_scrapper.article_sharing import SHARE_ID, shared_workspace
from news_scrapper.newsroom_visibility import general_news_items, is_regional_newsroom_only
from news_scrapper.recommendation.identity import bind_viewer_request, set_viewer_cookie
from news_scrapper.recommendation.knox_identity import identity_mode, knox_enabled, is_knox_principal, validate_identity_config
from news_scrapper.access_control import service as capability_service
from news_scrapper.source_catalog import (
    build_shadow_briefing,
    canonical_url as canonical_source_url,
    load_sites,
    normalize_site,
    write_shadow_catalog,
)
from core.profile import client_ip as resolve_client_ip
from core.profile import normalize_ip
from core.profile import resolve_profile
from core.settings import (
    FRONTEND_DIST,
    MODEL_ROOT,
    NEWS_CONFIG_DIR,
    NEWS_CRAWLER_DIR,
    NEWS_RUNTIME_DIR,
    PROJECT_ROOT,
    ensure_runtime_directories,
    migrate_legacy_news_runtime,
    migrate_unified_news_state,
    model_path as resolve_model_path,
)


# Load the local backend configuration before models, adapters, or security
# settings read environment variables.  Existing process environment values win
# over .env so production launchers can override this file safely.
BASE_DIR = PROJECT_ROOT
load_dotenv(PROJECT_ROOT / ".env", override=False)
from core.deployment_role import deployment_role, require_worker_entry
SCHEDULER_ONLY = deployment_role() == "scheduler_worker"
require_worker_entry()
if SCHEDULER_ONLY:
    # The headless worker does not ship or serve the employee Hunt feature.
    def record_discovery_hunt(*_args, **_kwargs):
        return None
else:
    from news_scrapper.discovery_hunt.service import record_best_effort as record_discovery_hunt
ensure_runtime_directories()
_sqlite_authoritative_requested = os.environ.get("INTELLIGENCE_SQLITE_AUTHORITATIVE", "").strip().lower() in {"1","true","yes","on"}
migrate_legacy_news_runtime(migrate_history=not _sqlite_authoritative_requested)
UNIFIED_MIGRATION_REPORT = migrate_unified_news_state(migrate_history=not _sqlite_authoritative_requested)
enforce_single_worker_configuration()


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_csv(name: str, default: str = "") -> set[str]:
    return {
        value.strip()
        for value in os.environ.get(name, default).split(",")
        if value.strip()
    }


def env_ip_set(name: str, default: str = "") -> set[str]:
    """Read a comma-separated IP allowlist using one canonical form."""

    return {normalize_ip(value) for value in env_csv(name, default)}


def env_ip_map(name: str, default: str = "") -> dict[str, str]:
    result = {}
    for entry in os.environ.get(name, default).split(","):
        if ":" not in entry:
            continue
        address, label = entry.split(":", 1)
        if address.strip() and label.strip():
            result[normalize_ip(address)] = label.strip()
    return result


try:
    from news_scrapper.adapters.samsung_web_search import (
        check_samsung_web_search,
        enrich_article_with_web_search,
    )
except Exception as adapter_error:
    check_samsung_web_search = None
    enrich_article_with_web_search = None
    print(f"[ADAPTER] Samsung Web Search unavailable: {adapter_error}", flush=True)

try:
    from news_scrapper.adapters.samsung_chat import (
        check_samsung_chat,
        summarize_article_with_chat,
    )
except Exception as adapter_error:
    check_samsung_chat = None
    summarize_article_with_chat = None
    print(f"[ADAPTER] Samsung Chat unavailable: {adapter_error}", flush=True)

try:
    from news_scrapper.adapters.article_metadata import enrich_article_image_metadata
except Exception as adapter_error:
    enrich_article_image_metadata = None
    print(f"[ADAPTER] Article metadata unavailable: {adapter_error}", flush=True)

# ==========================================
# AI GATEKEEPER MODEL LOADING
# ==========================================
print("Waking up the AI Gatekeeper...")

BOUNCER_MODEL_FILENAMES = {
    "default": "bouncer_model.pkl",
}

try:
    current_dir = str(NEWS_RUNTIME_DIR)
    model_folder = str(resolve_model_path("all-MiniLM-L6-v2", "local_miniLM_model"))
    bouncer_embedder = SentenceTransformer(model_folder)
    bouncer_models = {}

    for profile_name, model_filename in BOUNCER_MODEL_FILENAMES.items():
        model_path = os.path.join(current_dir, model_filename)
        if not os.path.exists(model_path):
            print(f"No {profile_name} bouncer found yet: {model_filename}")
            continue
        try:
            with open(model_path, "rb") as f:
                bouncer_models[profile_name] = pickle.load(f)
            print(f"Loaded {profile_name} bouncer: {model_filename}")
        except Exception as model_error:
            print(
                f"Could not load {profile_name} bouncer "
                f"({model_filename}): {model_error}"
            )

    bouncer_model = bouncer_models.get("default")
    if bouncer_models:
        print("AI Gatekeeper is awake with the unified model.")
    else:
        print("No bouncer models loaded. Scanning without filter.")
except Exception as e:
    print(f"Warning: Gatekeeper not found. Scanning without filter. Error: {e}")
    bouncer_embedder = None
    bouncer_models = {}
    bouncer_model = None

# ==========================================
# CONFIGURATION
# ==========================================
MORNING_KEYWORDS = (
    "OpenAI , Robot , Samsung , LG , Sony , Nvidia , TCL , OLED , QNED , "
    "Artificial Intelligence, chatGPT , Anthropic , Claude , Gemini , LED , "
    "Robotics , Television , TV , display , Grok , GPU , Processor , Jio , TPU"
)
BROADCAST_MORNING_KEYWORDS = (
    "DTH, Cable TV, IPTV, Broadcast, Digital terrestrial transmission, DTT, "
    "DVB S, DVB S2, DVB C, DVB C2, DVB T, DVB T2, conditional access system, "
    "digital rights management, FAST, OTT, Connected TV, Tuner, Set top box, "
    "Linear ad insertion, Linear ads, TRAI, MIB, broadcast regulation, HBB TV, "
    "DVB I, 5G broadcast, D2M"
)
DIRECTOR_KEY = os.environ.get("DIRECTOR_KEY", "1357")
ANALYTICS_KEY = os.environ.get("ANALYTICS_KEY", DIRECTOR_KEY)
GATEKEEPER_KEY = os.environ.get("GATEKEEPER_KEY", DIRECTOR_KEY)
APP_ENV = os.environ.get("NEWSSCRAPPER_ENV", "development").strip().lower()
ROOT_DIR = str(NEWS_RUNTIME_DIR)
HISTORY_DIR = os.path.join(ROOT_DIR, "history_archive")
MANUAL_LOG_FILE = os.path.join(ROOT_DIR, "manual_search_logs.xlsx")
WORKFLOW_FILE = os.path.join(ROOT_DIR, "workflow_store.json")
TRAINING_FILE = os.path.join(ROOT_DIR, "trainingData.json")
NOT_INTERESTED_FILE = os.path.join(ROOT_DIR, "not_interested_store.json")
NOT_INTERESTED_EXPIRY_HOURS = 22
USAGE_TRACKER_FILE = os.path.join(ROOT_DIR, "usage_tracker.json")
ACTIVITY_STORE = ActivityStore(Path(ROOT_DIR) / "analytics.db")
VIEWER_PROFILES_FILE = os.path.join(ROOT_DIR, "viewer_profiles.json")
VIEWER_HIDDEN_FILE = os.path.join(ROOT_DIR, "viewer_hidden_store.json")
VIEWER_SAVED_FILE = os.path.join(ROOT_DIR, "viewer_saved_store.json")
VIEWER_BRIEFING_FILE = os.path.join(ROOT_DIR, "viewer_url_briefings.json")
VIEWER_IDENTITY_CLAIMS_FILE = os.path.join(ROOT_DIR, "viewer_identity_claims.json")
VIEWER_PERSONALIZATION_FILE = os.path.join(ROOT_DIR, "viewer_personalization.json")
IP_HASH_SECRET = os.environ.get("NEWSSCRAPPER_IP_HASH_SECRET", "development-only-change-this-secret")
if APP_ENV in {"production", "prod"}:
    if IP_HASH_SECRET == "development-only-change-this-secret":
        raise RuntimeError("NEWSSCRAPPER_IP_HASH_SECRET must be changed in production.")
    if len(DIRECTOR_KEY) < 6 or len(ANALYTICS_KEY) < 6 or len(GATEKEEPER_KEY) < 6:
        raise RuntimeError("Production approval, analytics, and Gatekeeper keys must contain at least six characters.")
SCRAPY_ROBOTSTXT_OBEY = env_bool("SCRAPY_ROBOTSTXT_OBEY", True)
SCHEDULER_ENABLED = env_bool("SCHEDULER_ENABLED", True)
SCHEDULER_INTERVAL_SECONDS = 4 * 60 * 60
SCHEDULER_BUSY_RECHECK_SECONDS = 30
SCHEDULER_IO_WORKERS = max(1, min(4, int(os.environ.get("SCHEDULER_IO_WORKERS", "3"))))
PIPELINE_PROGRESS_EVERY = max(1, int(os.environ.get("PIPELINE_PROGRESS_EVERY", "1")))
SCHEDULER_CLUSTER_TIMEOUT_SECONDS = max(60, int(os.environ.get("SCHEDULER_CLUSTER_TIMEOUT_SECONDS", "10800")))
BOUNCER_TRAIN_TIMEOUT_SECONDS = max(60, int(os.environ.get("BOUNCER_TRAIN_TIMEOUT_SECONDS", "1800")))
UNIFIED_CORPUS_SHADOW_ENABLED = env_bool("UNIFIED_CORPUS_SHADOW_ENABLED", False)
UNIFIED_CORPUS_ENABLED = env_bool("UNIFIED_CORPUS_ENABLED", True)
LEGACY_PROFILE_ROUTING_ENABLED = env_bool("LEGACY_PROFILE_ROUTING_ENABLED", False)
HISTORY_RETENTION_DAYS = max(1, int(os.environ.get("HISTORY_RETENTION_DAYS", "30")))
CRAWL_LOOKBACK_DAYS = max(1, int(os.environ.get("CRAWL_LOOKBACK_DAYS", "1")))
WEB_SEARCH_ENRICHMENT_ENABLED = env_bool("WEB_SEARCH_ENRICHMENT_ENABLED", False)
WEB_SEARCH_REQUIRE_SUCCESS = env_bool("WEB_SEARCH_REQUIRE_SUCCESS", False)
WEB_SEARCH_REQUIRE_KEYWORD_MATCH = env_bool(
    "WEB_SEARCH_REQUIRE_KEYWORD_MATCH", True
)
WEB_SEARCH_MAX_ENRICH_PER_RUN = max(0, int(os.environ.get("WEB_SEARCH_MAX_ENRICH_PER_RUN", "0")))
WEB_SEARCH_ENRICH_DELAY_SECONDS = max(0.0, float(os.environ.get("WEB_SEARCH_ENRICH_DELAY_SECONDS", "0")))
WEB_SEARCH_DEGRADE_MIN_ATTEMPTS = max(
    1, int(os.environ.get("WEB_SEARCH_DEGRADE_MIN_ATTEMPTS", "5"))
)
WEB_SEARCH_DEGRADE_FAILURE_RATIO = min(
    1.0,
    max(0.0, float(os.environ.get("WEB_SEARCH_DEGRADE_FAILURE_RATIO", "0.5"))),
)
FINAL_CHAT_SUMMARY_ENABLED = env_bool("FINAL_CHAT_SUMMARY_ENABLED", False)
FINAL_CHAT_SUMMARY_DELAY_SECONDS = max(0.0, float(os.environ.get("FINAL_CHAT_SUMMARY_DELAY_SECONDS", "0")))
FINAL_CHAT_SUMMARY_MAX_ARTICLES = max(0, int(os.environ.get("FINAL_CHAT_SUMMARY_MAX_ARTICLES", "0")))
SAMSUNG_PIPELINE_ENABLED = env_bool(
    "SAMSUNG_PIPELINE_ENABLED",
    WEB_SEARCH_ENRICHMENT_ENABLED and FINAL_CHAT_SUMMARY_ENABLED,
)
if SAMSUNG_PIPELINE_ENABLED:
    WEB_SEARCH_ENRICHMENT_ENABLED = True
    FINAL_CHAT_SUMMARY_ENABLED = True
    WEB_SEARCH_REQUIRE_SUCCESS = True
SAMSUNG_DISCOVERY_ONLY = SAMSUNG_PIPELINE_ENABLED and env_bool(
    "SAMSUNG_DISCOVERY_ONLY", True
)
SAMSUNG_PIPELINE_CREDENTIALS_READY = all(
    os.environ.get(name, "").strip()
    for name in (
        "SAMSUNG_WEB_SEARCH_CLIENT",
        "SAMSUNG_WEB_SEARCH_TOKEN",
        "SAMSUNG_CHAT_CLIENT",
        "SAMSUNG_CHAT_TOKEN",
        "SAMSUNG_CHAT_MODEL_ID",
    )
)
if SAMSUNG_PIPELINE_ENABLED and not SAMSUNG_PIPELINE_CREDENTIALS_READY:
    print(
        "[PIPELINE] Samsung pipeline is enabled but one or more Web Search/"
        "Chat credentials are missing. Existing briefings remain available, "
        "but new Samsung extraction cannot complete until configuration is fixed.",
        flush=True,
    )
SAMSUNG_CACHE_MAX_ITEMS = max(
    100, int(os.environ.get("SAMSUNG_CACHE_MAX_ITEMS", "2500"))
)
SAMSUNG_HEALTH_CACHE_SECONDS = max(
    0, int(os.environ.get("SAMSUNG_HEALTH_CACHE_SECONDS", "900"))
)
SAMSUNG_PIPELINE_CACHE_DIR = NEWS_RUNTIME_DIR / "samsung_pipeline_cache"
WEB_SEARCH_CACHE = JsonStore(
    SAMSUNG_PIPELINE_CACHE_DIR / "web_search_success.json", dict
)
CHAT_SUMMARY_CACHE = JsonStore(
    SAMSUNG_PIPELINE_CACHE_DIR / "chat_summary_success.json", dict
)
pipeline_health_lock = threading.Lock()
pipeline_health_cache = {"checked_at": 0.0, "result": None}
pipeline_accounting_lock = threading.Lock()
LAST_PIPELINE_ACCOUNTING: dict[str, dict] = {}


def resolve_pipeline_capabilities(force=False):
    """Choose external or local stages once, before a crawler is launched."""

    if not SAMSUNG_PIPELINE_ENABLED:
        return {
            "web_search": False,
            "chat": False,
            "discovery_only": False,
            "summary_engine": "local_bart",
            "mode": "local_scrapy_bart",
        }

    now = time.monotonic()
    with pipeline_health_lock:
        cached = pipeline_health_cache.get("result")
        age = now - float(pipeline_health_cache.get("checked_at") or 0)
        if (
            not force
            and isinstance(cached, dict)
            and age <= SAMSUNG_HEALTH_CACHE_SECONDS
        ):
            print(
                f"[PIPELINE:PRECHECK] Reusing {round(age)}s-old capability "
                f"result: {cached['mode']}.",
                flush=True,
            )
            return dict(cached)

        print(
            "[PIPELINE:PRECHECK] Testing Samsung Web Search and Samsung Chat "
            "before crawling starts...",
            flush=True,
        )
        web_result = (
            check_samsung_web_search()
            if check_samsung_web_search is not None
            else {"available": False, "error": "Web Search adapter import failed"}
        )
        chat_result = (
            check_samsung_chat()
            if check_samsung_chat is not None
            else {"available": False, "error": "Chat adapter import failed"}
        )
        web_available = bool(web_result.get("available"))
        chat_available = bool(chat_result.get("available"))

        if web_available:
            print(
                f"[PIPELINE:PRECHECK] PASS Samsung Web Search "
                f"({web_result.get('latency_ms', '?')} ms). Scrapy will discover "
                "URLs only; exact Web Search references and targeted completion "
                "will supply article text.",
                flush=True,
            )
        else:
            print(
                "[PIPELINE:PRECHECK] FAIL Samsung Web Search: "
                f"{web_result.get('error', 'unknown failure')}. FALLBACK: Scrapy "
                "will crawl and extract complete article text in this run.",
                flush=True,
            )
        if chat_available:
            print(
                f"[PIPELINE:PRECHECK] PASS Samsung Chat "
                f"({chat_result.get('latency_ms', '?')} ms). Chat will generate "
                "the lead, bullets, intent, and Why This Matters.",
                flush=True,
            )
        else:
            print(
                "[PIPELINE:PRECHECK] FAIL Samsung Chat: "
                f"{chat_result.get('error', 'unknown failure')}. FALLBACK: local "
                "BART will summarize and local FLAN-T5 will serve strategic insight.",
                flush=True,
            )

        if web_available and chat_available:
            mode = "samsung_web_search_and_chat"
        elif web_available:
            mode = "samsung_web_search_local_bart"
        elif chat_available:
            mode = "scrapy_extraction_samsung_chat"
        else:
            mode = "local_scrapy_bart"
        result = {
            "web_search": web_available,
            "chat": chat_available,
            "discovery_only": web_available and SAMSUNG_DISCOVERY_ONLY,
            "summary_engine": "samsung_chat" if chat_available else "local_bart",
            "mode": mode,
            "web_search_check": web_result,
            "chat_check": chat_result,
        }
        pipeline_health_cache.update({"checked_at": now, "result": dict(result)})
        print(f"[PIPELINE:PRECHECK] Selected run mode: {mode}.", flush=True)
        return result

# ==========================================
# PROFILE ROUTING AND STORAGE
# ==========================================
DEFAULT_PROFILE = "default"
BROADCAST_PROFILE = "broadcast"
UNIFIED_PROFILE = DEFAULT_PROFILE
BROADCAST_SPECIAL_IPS = env_ip_set(
    "BROADCAST_SPECIAL_IPS",
    "",
)
ANALYTICS_ALLOWED_IPS = env_ip_set(
    "ANALYTICS_ALLOWED_IPS",
    "127.0.0.1,::1",
)
GATEKEEPER_ALLOWED_IPS = env_ip_set(
    "GATEKEEPER_ALLOWED_IPS",
    "127.0.0.1,::1",
)
PROFILE_SETTINGS_ALLOWED_IPS = env_ip_set(
    "PROFILE_SETTINGS_ALLOWED_IPS",
    "127.0.0.1,::1",
)
SYSTEM_STATUS_ALLOWED_IPS = env_ip_set(
    "SYSTEM_STATUS_ALLOWED_IPS",
    "127.0.0.1,::1",
)
TRUSTED_PROXY_IPS = env_ip_set("TRUSTED_PROXY_IPS", "127.0.0.1,::1")

DEFAULT_SITES_FILE = str(NEWS_CONFIG_DIR / "sites.json")
BROADCAST_SITES_FILE = str(NEWS_CONFIG_DIR / "sites_broadcast.json")
INTELLIGENCE_STORE_DIR = os.path.join(ROOT_DIR, "intelligence_store")
UNIFIED_HISTORY_DIR = os.path.join(INTELLIGENCE_STORE_DIR, "unified", "history")
INTELLIGENCE_SQLITE_SHADOW_ENABLED = env_bool("INTELLIGENCE_SQLITE_SHADOW_ENABLED", False)
INTELLIGENCE_DB = IntelligenceStore(Path(INTELLIGENCE_STORE_DIR) / "intelligence.db")
EMPLOYEE_DIRECTORY = EmployeeDirectory(Path(ROOT_DIR) / "employee_directory.db")
TECHAXIS_DIRECTORY_ENABLED = env_bool("TECHAXIS_DIRECTORY_ENABLED", False)
INTELLIGENCE_SQLITE_AUTHORITATIVE = env_bool("INTELLIGENCE_SQLITE_AUTHORITATIVE", False)
if INTELLIGENCE_SQLITE_AUTHORITATIVE and not UNIFIED_CORPUS_ENABLED:
    raise RuntimeError("SQLite authoritative mode requires unified corpus")
BRIEFING_REPOSITORY = BriefingRepository(
    INTELLIGENCE_DB, UNIFIED_HISTORY_DIR, authoritative=INTELLIGENCE_SQLITE_AUTHORITATIVE,
)

def read_briefing_payload(path):
    return BRIEFING_REPOSITORY.read(path)

def briefing_signatures(paths):
    return BRIEFING_REPOSITORY.signatures(paths)

def briefing_mtime(path):
    return BRIEFING_REPOSITORY.mtime(path)

def briefing_read_scope():
    return BRIEFING_REPOSITORY.read_scope()

def _briefing_snapshot(fn):
    from functools import wraps
    @wraps(fn)
    def wrapped(*args, **kwargs):
        with briefing_read_scope():
            return fn(*args, **kwargs)
    return wrapped



def merge_keyword_packs(*packs):
    values = []
    for pack in packs:
        values.extend(part.strip() for part in str(pack or "").split(","))
    return ", ".join(dict.fromkeys(value for value in values if value))


UNIFIED_MORNING_KEYWORDS = merge_keyword_packs(
    MORNING_KEYWORDS,
    BROADCAST_MORNING_KEYWORDS,
)

PROFILE_CONFIGS = {
    DEFAULT_PROFILE: {
        "label": "Unified Intelligence",
        "keywords": UNIFIED_MORNING_KEYWORDS,
        "sites_file": DEFAULT_SITES_FILE,
        "history_dir": UNIFIED_HISTORY_DIR,
        "use_bouncer": True,
    },
    # Rollback metadata only. Serving functions normalize this legacy name to
    # DEFAULT_PROFILE while unified mode is active.
    BROADCAST_PROFILE: {
        "label": "Legacy Broadcast Rollback",
        "keywords": BROADCAST_MORNING_KEYWORDS,
        "sites_file": BROADCAST_SITES_FILE,
        "history_dir": os.path.join(INTELLIGENCE_STORE_DIR, BROADCAST_PROFILE, "history"),
        "use_bouncer": True,
    },
}
WORKFLOW_FILES = {
    DEFAULT_PROFILE: WORKFLOW_FILE,
    BROADCAST_PROFILE: WORKFLOW_FILE,
}
NOT_INTERESTED_FILES = {
    DEFAULT_PROFILE: NOT_INTERESTED_FILE,
    BROADCAST_PROFILE: NOT_INTERESTED_FILE,
}
TRAINING_FILES = {
    DEFAULT_PROFILE: TRAINING_FILE,
    BROADCAST_PROFILE: TRAINING_FILE,
}
BOUNCER_MODEL_FILES = {
    DEFAULT_PROFILE: os.path.join(ROOT_DIR, "bouncer_model.pkl"),
    BROADCAST_PROFILE: os.path.join(ROOT_DIR, "bouncer_model.pkl"),
}
REGION_LEARNING_FILES = {
    DEFAULT_PROFILE: os.path.join(ROOT_DIR, "region_learning.json"),
    BROADCAST_PROFILE: os.path.join(ROOT_DIR, "region_learning.json"),
}

# Personnel/network mappings are deployment data, never source-code defaults.
# Configure them only in the untracked .env file on the internal server.
TEAM_IP_MAP = env_ip_map("TEAM_IP_MAP")


def get_client_ip(request: Request = None):
    if not request:
        return "unknown"
    return resolve_client_ip(
        request.client.host if request.client else "unknown",
        request.headers,
        TRUSTED_PROXY_IPS,
    )


def request_rate_identity(request: Request):
    return get_private_viewer_key(request) if knox_enabled() else get_client_ip(request)


def get_profile_for_request(request: Request = None):
    if UNIFIED_CORPUS_ENABLED and not LEGACY_PROFILE_ROUTING_ENABLED:
        return UNIFIED_PROFILE
    if knox_enabled():
        # Knox deployments use the shared/default corpus, not network audiences.
        return DEFAULT_PROFILE
    client_ip = get_client_ip(request)
    if request:
        requested_profile = (
            request.headers.get("x-sense-profile")
            or request.query_params.get("profile")
            or ""
        ).strip().lower()
        # Explicit switching is a developer/operations feature. Ordinary users
        # are always assigned from their real client IP.
        if (
            requested_profile in PROFILE_CONFIGS
            and client_ip in PROFILE_SETTINGS_ALLOWED_IPS
        ):
            return requested_profile

    return resolve_profile(
        client_ip,
        BROADCAST_SPECIAL_IPS,
        requested_profile=requested_profile if request else "",
        switch_allowed_ips=PROFILE_SETTINGS_ALLOWED_IPS,
    )


def get_active_profile_name(request: Request = None):
    return get_profile_for_request(request)


def public_profile_name(profile: str) -> str:
    return "unified" if UNIFIED_CORPUS_ENABLED else profile


def get_profile_config(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    return PROFILE_CONFIGS.get(profile, PROFILE_CONFIGS[DEFAULT_PROFILE])


def get_sites_file_for_profile(profile: str):
    return DEFAULT_SITES_FILE if UNIFIED_CORPUS_ENABLED else get_profile_config(profile)["sites_file"]


def get_profile_history_dir(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    history_dir = get_profile_config(profile)["history_dir"]
    os.makedirs(history_dir, exist_ok=True)
    return history_dir


def ensure_profile_storage():
    profiles = [UNIFIED_PROFILE] if UNIFIED_CORPUS_ENABLED else list(PROFILE_CONFIGS)
    for profile in profiles:
        os.makedirs(get_profile_history_dir(profile), exist_ok=True)


def get_profile_history_files(profile: str, include_legacy_default: bool = True):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    files = glob.glob(os.path.join(get_profile_history_dir(profile), "*.json"))
    if INTELLIGENCE_SQLITE_AUTHORITATIVE:
        files = [p for p in files if not os.path.basename(p).startswith("briefing_")]
        return BRIEFING_REPOSITORY.files() + files
    if include_legacy_default and profile == DEFAULT_PROFILE and not UNIFIED_CORPUS_ENABLED:
        files.extend(glob.glob(os.path.join(HISTORY_DIR, "*.json")))
    return list(dict.fromkeys(os.path.abspath(file_path) for file_path in files))


def resolve_profile_history_file(filename: str, profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    safe_name = Path(filename).name
    profile_path = os.path.join(get_profile_history_dir(profile), safe_name)
    if INTELLIGENCE_SQLITE_AUTHORITATIVE and safe_name.startswith("briefing_"):
        return profile_path if BRIEFING_REPOSITORY.owns(profile_path) and BRIEFING_REPOSITORY.exists(profile_path) else None
    if os.path.exists(profile_path):
        return profile_path
    legacy_path = os.path.join(HISTORY_DIR, safe_name)
    if not UNIFIED_CORPUS_ENABLED and profile == DEFAULT_PROFILE and os.path.exists(legacy_path):
        return legacy_path
    return None


def get_latest_briefing_file_for_profile(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    if INTELLIGENCE_SQLITE_AUTHORITATIVE:
        return BRIEFING_REPOSITORY.latest()
    files = glob.glob(os.path.join(get_profile_history_dir(profile), "briefing_*.json"))
    if not UNIFIED_CORPUS_ENABLED and profile == DEFAULT_PROFILE and not files:
        files = glob.glob(os.path.join(HISTORY_DIR, "briefing_*.json"))
    valid_files = []
    for file_path in files:
        try:
            with open(file_path, "r", encoding="utf-8") as file_obj:
                if json.load(file_obj):
                    valid_files.append(file_path)
        except Exception:
            continue
    return max(valid_files, key=os.path.getmtime) if valid_files else None


def _mirror_intelligence_file(path):
    # Shadow mode cannot invalidate successful JSON publication or a paired
    # administrative transaction. Reconciliation retries failed imports.
    if INTELLIGENCE_SQLITE_AUTHORITATIVE or not INTELLIGENCE_SQLITE_SHADOW_ENABLED or not UNIFIED_CORPUS_ENABLED:
        return
    if Path(path).resolve().parent != Path(UNIFIED_HISTORY_DIR).resolve():
        return
    try:
        report = INTELLIGENCE_DB.import_file(path)
        print(f"[INTELLIGENCE DB] Mirrored {report['filename']}: {report['count']} articles.", flush=True)
    except Exception as error:
        print(f"[INTELLIGENCE DB] Shadow write FAILED; JSON retained: {type(error).__name__}", flush=True)


def _reconcile_intelligence_shadow(*, prune=False):
    if INTELLIGENCE_SQLITE_AUTHORITATIVE or not INTELLIGENCE_SQLITE_SHADOW_ENABLED or not UNIFIED_CORPUS_ENABLED:
        return
    try:
        with briefing_lock:
            report = INTELLIGENCE_DB.sync_directory(UNIFIED_HISTORY_DIR, verify_all=not prune)
            if prune and report["files"] and not report["errors"]:
                cutoff = int((time.time() - HISTORY_RETENTION_DAYS * 86400) * 10**9)
                INTELLIGENCE_DB.prune_expired(cutoff)
        print(f"[INTELLIGENCE DB] Reconcile: {report['files']} files, "
              f"{report['changed']} changed, {report['occurrences']} article occurrences, "
              f"{len(report['errors'])} errors.", flush=True)
        if report["errors"]:
            print(f"[INTELLIGENCE DB] Import errors: {report['errors']}", flush=True)
    except Exception as error:
        print(f"[INTELLIGENCE DB] Reconciliation FAILED; JSON retained: {type(error).__name__}", flush=True)


def purge_expired_history(profile: str, keep_days: int = HISTORY_RETENTION_DAYS):
    """Delete profile history older than the retention window.

    Workflow, selected, approved, and viewer data live in separate JSON stores,
    so retained user decisions are not removed with an expired briefing file.
    """

    cutoff = datetime.datetime.now().timestamp() - (keep_days * 86400)
    removed = 0
    for file_path in get_profile_history_files(profile, include_legacy_default=False):
        # Scheduler retention is committed with DB publication. Frozen JSON
        # archives are rollback backups and must not be deleted by this loop.
        if INTELLIGENCE_SQLITE_AUTHORITATIVE and BRIEFING_REPOSITORY.owns(file_path):
            continue
        try:
            if os.path.getmtime(file_path) < cutoff:
                os.remove(file_path)
                removed += 1
        except OSError as error:
            print(f"[RETENTION:{profile}] Could not remove {file_path}: {error}", flush=True)
    if removed:
        print(f"[RETENTION:{profile}] Removed {removed} briefing file(s) older than {keep_days} days.", flush=True)
    return removed


def get_workflow_file_for_request(request: Request = None):
    profile = get_profile_for_request(request)
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    return WORKFLOW_FILES.get(profile, WORKFLOW_FILE)


def get_not_interested_file_for_profile(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    return NOT_INTERESTED_FILES.get(profile, NOT_INTERESTED_FILE)


def get_training_file_for_profile(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    return TRAINING_FILES.get(profile, TRAINING_FILE)


def get_bouncer_model_file_for_profile(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    return BOUNCER_MODEL_FILES.get(profile, BOUNCER_MODEL_FILES[DEFAULT_PROFILE])


def get_bouncer_model_for_profile(profile: str):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    return bouncer_models.get(profile) if bouncer_embedder is not None else None


def get_team_owner_for_ip(ip: str):
    return TEAM_IP_MAP.get(str(ip or "").strip())


def is_analytics_allowed_ip(ip: str) -> bool:
    return str(ip or "").strip() in ANALYTICS_ALLOWED_IPS


def require_analytics_access(request: Request, key: str = None):
    ip = get_client_ip(request)
    capability_service.require_capability(request, "analytics.view")
    return ip


def get_profile_debug_info(profile: str):
    config = get_profile_config(profile)
    latest_file = get_latest_briefing_file_for_profile(profile)
    return {
        "profile": profile,
        "label": config["label"],
        "sites_file": config["sites_file"],
        "sites_file_exists": os.path.exists(config["sites_file"]),
        "history_dir": config["history_dir"],
        "history_dir_exists": os.path.exists(config["history_dir"]),
        "latest_briefing": os.path.basename(latest_file) if latest_file else None,
        "bouncer_model_file": get_bouncer_model_file_for_profile(profile),
        "bouncer_model_exists": os.path.exists(get_bouncer_model_file_for_profile(profile)),
        "training_file": get_training_file_for_profile(profile),
        "training_file_exists": os.path.exists(get_training_file_for_profile(profile)),
        "not_interested_file": get_not_interested_file_for_profile(profile),
        "not_interested_file_exists": os.path.exists(get_not_interested_file_for_profile(profile)),
    }


BOUNCER_LOW_PRIORITY_THRESHOLD = 0.45
BOUNCER_HARD_DROP_THRESHOLD = 0.60

# ==========================================
# --- THREAD POOL FOR ML INFERENCE ---
# ==========================================
ml_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ml_worker")
gatekeeper_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gatekeeper_restore")
personal_briefing_executor = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="personal_briefing",
)

# Feedback can arrive faster than a local bouncer model can retrain.  A single
# worker consumes one request per profile at a time, while coalescing any votes
# that arrive during the current run into exactly one follow-up run.  This
# avoids both concurrent pickle writes and the old "already training; skip"
# data-loss behavior.
training_queue = queue.Queue()
training_queue_lock = threading.Lock()
training_queued_profiles = set()
training_running_profiles = set()
training_dirty_profiles = set()
training_worker = None
training_worker_stop = threading.Event()
TRAINING_APPLIED_STORE = JsonStore(NEWS_RUNTIME_DIR / "gatekeeper_training_applied.json", dict)

# ==========================================
# --- MULTI-USER JOB TRACKING ---
# ==========================================
crawl_semaphore = Semaphore(3)
active_jobs = {}

SCHEDULER_STATUS = {
    "is_active": False,
    "message": "System Ready.",
    "mode": "idle",
}
SCHEDULER_STATE_STORE = JsonStore(
    NEWS_RUNTIME_DIR / "scheduler_state.json",
    lambda: {
        "schema_version": 1,
        "status": "idle",
        "stage": "idle",
        "completed_partitions": [],
        "failures": [],
    },
)


def update_durable_scheduler_state(**changes):
    """Persist scheduler progress atomically for diagnostics and restart audits."""

    def updater(current):
        state = current if isinstance(current, dict) else {}
        return {"schema_version": 1, **state, "schedule_policy": "completion-v1", **changes}

    return SCHEDULER_STATE_STORE.update(updater)


def _load_briefing_articles(path):
    if not path:
        return []
    try:
        payload = read_briefing_payload(path)
        return payload if isinstance(payload, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def publish_unified_shadow(run_id):
    """Create non-serving parity artifacts after both legacy partitions succeed."""

    catalog_report = write_shadow_catalog(
        Path(DEFAULT_SITES_FILE),
        Path(BROADCAST_SITES_FILE),
        NEWS_RUNTIME_DIR,
    )
    default_items = _load_briefing_articles(
        get_latest_briefing_file_for_profile(DEFAULT_PROFILE)
    )
    broadcast_items = _load_briefing_articles(
        get_latest_briefing_file_for_profile(BROADCAST_PROFILE)
    )
    destination = (
        NEWS_RUNTIME_DIR
        / "unified_shadow"
        / "history"
        / f"briefing_{run_id}.json"
    )
    briefing_report = build_shadow_briefing(
        default_items,
        broadcast_items,
        destination,
        semantic=True,
    )
    report = {
        "schema_version": 1,
        "run_id": run_id,
        "catalog": catalog_report,
        "briefing": briefing_report,
        "serving_enabled": False,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds"
        ),
    }
    JsonStore(
        NEWS_RUNTIME_DIR / "unified_shadow" / "latest_parity_report.json",
        dict,
    ).write(report)
    return report

scheduler_lock = threading.Lock()
scheduler_process_lock = threading.Lock()
scheduler_shutdown_event = threading.Event()
scheduler_processes = {}
scheduler_wakeup = threading.Event()
scheduler_worker = None
scheduler_owner = None
scheduler_due_at = None
scheduler_manual_requested = False
file_lock = threading.Lock()
pipeline_gate = CycleGate()
not_interested_lock = threading.Lock()
briefing_lock = threading.RLock()
tracker_lock = threading.Lock()
workflow_lock = threading.RLock()
sites_lock = threading.Lock()
viewer_hidden_lock = threading.Lock()
viewer_saved_lock = threading.RLock()
viewer_briefing_lock = threading.RLock()
viewer_identity_lock = threading.RLock()
region_learning_lock = threading.Lock()
dropped_lock = threading.Lock()
opinion_lock = threading.Lock()
insight_cache_lock = threading.Lock()
gatekeeper_queue_lock = threading.Lock()
insight_cache = {}
# Archive search cache: bounded process-local, single-worker safe
_archive_search_cache: dict[str, tuple[float, list[dict], list[dict]]] = {}
_archive_search_cache_lock = threading.RLock()
_archive_search_cache_hits = 0
_archive_search_cache_misses = 0

def _archive_cache_get(file_path: str, signature=None):
    """Return cached (articles, searchable) if mtime matches, else None."""
    global _archive_search_cache_hits, _archive_search_cache_misses
    try:
        mtime = signature if signature is not None else os.path.getmtime(file_path)
    except OSError:
        with _archive_search_cache_lock:
            _archive_search_cache.pop(file_path, None)
        return None
    with _archive_search_cache_lock:
        entry = _archive_search_cache.get(file_path)
        if entry and entry[0] == mtime:
            _archive_search_cache_hits += 1
            return entry[1], entry[2]
        _archive_search_cache_misses += 1
    return None

def _archive_cache_set(file_path: str, articles: list[dict], searchable: list[dict], signature=None):
    try:
        mtime = signature if signature is not None else os.path.getmtime(file_path)
    except OSError:
        return
    with _archive_search_cache_lock:
        # bound memory: keep at most 200 files (30 days retention makes this safe)
        if len(_archive_search_cache) >= 200 and file_path not in _archive_search_cache:
            # evict oldest
            oldest = next(iter(_archive_search_cache))
            _archive_search_cache.pop(oldest, None)
        _archive_search_cache[file_path] = (mtime, articles, searchable)

def _archive_cache_invalidate_removed(current_files: set[str]):
    with _archive_search_cache_lock:
        for key in list(_archive_search_cache.keys()):
            if key not in current_files:
                _archive_search_cache.pop(key, None)

CLOSE_FDS = platform.system() != "Windows"

if not os.path.exists(HISTORY_DIR):
    os.makedirs(HISTORY_DIR)

# ==========================================
# --- INITIALIZE HUGGING FACE OPINION ENGINE ---
# ==========================================
print("Initializing Hugging Face Opinion Engine (Local)...")
if SAMSUNG_PIPELINE_ENABLED:
    # Samsung Chat supplies both the structured summary and strategic
    # implication. Avoid holding FLAN-T5 in memory when that production path is
    # active.
    tokenizer = None
    model = None
    print("Opinion Engine delegated to Samsung Chat; local FLAN-T5 not loaded.")
else:
    try:
        # This is a local folder, not a Hugging Face Hub model name. The folder
        # contains config/tokenizer files plus model.safetensors.
        opinion_model_path = str(resolve_model_path("flan-t5-local", "flan-t5-local"))

        # local_files_only=True tells Transformers to load only files already
        # present on disk. It should not try to download missing artifacts.
        tokenizer = AutoTokenizer.from_pretrained(opinion_model_path, local_files_only=True)
        model = AutoModelForSeq2SeqLM.from_pretrained(opinion_model_path, local_files_only=True)
        print("Opinion Engine Ready.")
    except Exception as e:
        print(f"Opinion Engine Failed to Load: {e}")
        tokenizer = None
        model = None

opinion_model_load_attempted = model is not None


def ensure_local_opinion_model():
    """Lazily load FLAN-T5 when Samsung Chat is unavailable at runtime."""

    global tokenizer, model, opinion_model_load_attempted
    if model is not None and tokenizer is not None:
        return True
    with opinion_lock:
        if model is not None and tokenizer is not None:
            return True
        if opinion_model_load_attempted:
            return False
        opinion_model_load_attempted = True
        try:
            opinion_model_path = str(
                resolve_model_path("flan-t5-local", "flan-t5-local")
            )
            print(
                "[PIPELINE:FALLBACK] Loading local FLAN-T5 for Why This "
                "Matters because Samsung Chat is unavailable.",
                flush=True,
            )
            tokenizer = AutoTokenizer.from_pretrained(
                opinion_model_path, local_files_only=True
            )
            model = AutoModelForSeq2SeqLM.from_pretrained(
                opinion_model_path, local_files_only=True
            )
            print("[PIPELINE:FALLBACK] Local FLAN-T5 ready.", flush=True)
            return True
        except Exception as error:
            print(
                "[PIPELINE:FALLBACK] Local FLAN-T5 failed to load: "
                f"{type(error).__name__}: {error}. Deterministic insight "
                "fallback remains active.",
                flush=True,
            )
            tokenizer = None
            model = None
            return False


def generate_opinion(text):
    """Generate a short executive opinion using local FLAN-T5 when available."""

    # If the local model failed to load, export generation degrades gracefully
    # instead of calling an external API.
    if not text or not ensure_local_opinion_model():
        return "Insight generation unavailable."

    try:
        # Only the first 500 chars are used to keep generation fast and bounded.
        prompt = f"Briefly analyze this news and give a one-sentence professional opinion: {text[:500]}"

        # The model object is shared across requests. The lock prevents two
        # threads from calling generate() on the same local model at once.
        with opinion_lock:
            inputs = tokenizer(
                prompt, return_tensors="pt", max_length=512, truncation=True
            )
            outputs = model.generate(**inputs, max_new_tokens=40, do_sample=False)

        return tokenizer.decode(outputs[0], skip_special_tokens=True)

    except Exception as e:
        print(f"Insight Gen Error: {e}")
        return "Could not compute insight."


def fallback_why_it_matters(item):
    source_count = int(item.get("source_count", 1) or 1)
    category = str(item.get("category", "technology intelligence") or "technology intelligence")
    category_lower = category.lower()
    if "broadcast" in category_lower:
        consequence = (
            "For Samsung's TV and connected-device businesses, broadcast developments "
            "could affect content distribution, viewing experiences or platform "
            "partnerships. Samsung could monitor whether the change affects service "
            "availability, interoperability, advertising models or demand for "
            "compatible devices before considering product or ecosystem changes."
        )
    elif re.search(r"\b(?:ai|ml)\b|artificial intelligence|machine learning", category_lower):
        consequence = (
            "AI developments could matter to Samsung's device, software and "
            "semiconductor businesses through changes in on-device capabilities, "
            "compute efficiency or demand for memory and processing hardware. "
            "Samsung could assess the relevant performance, cost and deployment "
            "trade-offs and monitor whether competitors or customers adopt the "
            "technology before drawing product or investment conclusions."
        )
    elif any(term in category_lower for term in ("semiconductor", "memory", "foundry", "chip")):
        consequence = (
            "For Samsung's semiconductor businesses, this category of development "
            "could affect customer requirements, manufacturing competitiveness or "
            "demand for memory, foundry and system chips. Samsung could monitor "
            "changes in technology adoption, capacity, costs and competitive "
            "benchmarks to determine whether there is a material opportunity or "
            "risk for its semiconductor portfolio."
        )
    elif any(term in category_lower for term in ("display", "television", "device", "mobile", "smartphone", "appliance")):
        consequence = (
            "For Samsung's device and display businesses, this development could "
            "have implications for product differentiation, component choices, "
            "customer expectations or ecosystem compatibility. Samsung could "
            "evaluate relevant changes in performance, cost and adoption, "
            "and monitor whether they create a meaningful competitive advantage "
            "or require a response in future product planning."
        )
    else:
        consequence = (
            "This development may warrant monitoring from Samsung's enterprise-wide "
            "perspective if it affects customer demand, technology adoption, "
            "competitive positioning, supply chains or regulatory requirements. "
            "The most relevant Samsung business would need to establish its "
            "actual exposure before treating the news as an opportunity or risk; "
            "a direct business impact cannot be established by this fallback alone."
        )
    return (
        f"{consequence} This is a category-level assessment, not a confirmed "
        f"Samsung impact; the article has {source_count} "
        f"source{'s' if source_count != 1 else ''}."
    )


def is_weak_generated_insight(insight, title, summary=""):
    normalized_insight = " ".join(
        re.findall(r"[a-z0-9]+", str(insight or "").lower())
    )
    normalized_summary = " ".join(
        re.findall(r"[a-z0-9]+", str(summary or "").lower())
    )
    generated_words = normalized_insight.split()
    title_words = set(re.findall(r"[a-z0-9]+", str(title or "").lower()))
    if len(generated_words) < 9:
        return True
    # Local generation can occasionally echo the first summary sentence even
    # when that sentence differs from the (sometimes generic) stored title.
    if (
        len(normalized_insight) >= 24
        and normalized_summary
        and normalized_insight in normalized_summary
    ):
        return True
    overlap = sum(1 for word in generated_words if word in title_words)
    return overlap / max(len(generated_words), 1) > 0.7


def generate_why_it_matters(item, profile=DEFAULT_PROFILE):
    title = str(item.get("title", "") or "").strip()
    summary = str(
        item.get("master_summary")
        or item.get("summary")
        or item.get("snippet")
        or ""
    ).strip()
    cache_key = hashlib.sha256(
        f"samsung-impact-v2|{profile}|{title}|{summary[:1200]}".encode("utf-8")
    ).hexdigest()

    with insight_cache_lock:
        cached = insight_cache.get(cache_key)
    if cached:
        cached_insight, cached_source = cached
        if not is_weak_generated_insight(cached_insight, title, summary):
            return cached_insight, f"{cached_source}-cache"
        # Older application versions cached occasional headline echoes. Do not
        # let those bypass the current quality gate for the lifetime of the
        # server process.
        with insight_cache_lock:
            insight_cache.pop(cache_key, None)

    if not summary or not ensure_local_opinion_model():
        insight = fallback_why_it_matters(item)
        source = "fallback"
    else:
        prompt = (
            "Explain why this news matters to Samsung and its businesses, "
            "not just one research centre. Write a 60-90 word paragraph in 3-4 "
            "sentences. Identify the relevant Samsung business or technology, "
            "explain the competitive opportunity, risk or commercial impact and "
            "what Samsung could evaluate or monitor. Use only the article facts "
            "and public business context; qualify uncertain implications and "
            "avoid inventing internal plans or repeating the headline. "
            f"Title: {title}. Summary: {summary[:1200]}"
        )
        try:
            with opinion_lock:
                inputs = tokenizer(
                    prompt,
                    return_tensors="pt",
                    max_length=512,
                    truncation=True,
                )
                outputs = model.generate(
                    **inputs,
                    max_new_tokens=128,
                    do_sample=False,
                )
            insight = tokenizer.decode(outputs[0], skip_special_tokens=True).strip()
            source = "flan-t5-local"
            if (
                is_weak_generated_insight(insight, title, summary)
                or len(insight.split()) < 30
                or not re.search(r"\bsamsung\b", insight, flags=re.I)
            ):
                insight = fallback_why_it_matters(item)
                source = "fallback-after-flan"
        except Exception as e:
            print(f"Why It Matters Gen Error: {e}")
            insight = fallback_why_it_matters(item)
            source = "fallback"

    with insight_cache_lock:
        if len(insight_cache) >= 1000:
            insight_cache.pop(next(iter(insight_cache)))
        insight_cache[cache_key] = (insight, source)
    return insight, source


# ==========================================
# --- TEAM ROUTING LOGIC ---
# ==========================================
def determine_target_team(title, summary):
    text = (title + " " + summary).lower()
    if any(k in text for k in ["cloud", "server", "aws", "azure"]):
        return "Cloud Team"
    elif any(k in text for k in ["hardware", "chip", "semiconductor", "nvidia"]):
        return "Hardware Team"
    elif any(k in text for k in ["robot", "robotics", "automation"]):
        return "Robotics Team"
    elif any(k in text for k in ["tv", "oled", "display", "tizen", "streaming"]):
        return "TV & Display Team"
    elif any(
        k in text
        for k in ["broadcast", "dth", "iptv", "ott", "dvb", "set top box", "trai", "mib"]
    ):
        return "Broadcast Team"
    else:
        return "ALL"


# ==========================================
# --- NEWS CATEGORIZATION ENGINE ---
# ==========================================
CATEGORY_MATRIX = {
    "AI Models": [
        "llm", "gpt", "gemini", "claude", "llama", "foundation model",
        "parameters", "openai", "anthropic", "neural network",
    ],
    "AI Agents": [
        "agent", "autonomous agent", "copilot", "ai assistant",
        "digital assistant", "virtual assistant",
    ],
    "Smart Features": [
        "smart feature", "intelligent feature", "auto-",
        "smart tracking", "adaptive", "predictive",
    ],
    "Form Factor": [
        "form factor", "foldable", "rollable", "wearable", "design",
        "chassis", "slimmer", "hinge",
    ],
    "New Product": [
        "launch", "unveil", "release", "debut", "announced",
        "new lineup", "introducing",
    ],
    "Robotics": [
        "robot", "humanoid", "boston dynamics", "automation",
        "bipedal", "robotic", "drone",
    ],
    "Services": [
        "subscription", "service", "cloud service",
        "platform as a service", "saas", "streaming",
    ],
    "Security": [
        "security", "privacy", "cybersecurity", "hack", "breach",
        "encryption", "knox", "malware",
    ],
    "Smart Home": [
        "smart home", "iot", "thermostat", "fridge", "appliance",
        "smartthings", "matter",
    ],
    "Display Tech": [
        "oled", "microled", "display", "screen", "monitor", "tv",
        "resolution", "nits", "panel",
    ],
    "Partnership": [
        "partnership", "collaboration", "team up", "teaming up",
        "joint venture", "partnered",
    ],
    "Research": [
        "research", "study", "paper", "breakthrough", "scientists",
        "developed a new", "laboratory",
    ],
    "Patent": [
        "patent", "trademark", "intellectual property", "uspto",
        "filed a patent",
    ],
    "Broadcasting": [
        "broadcast", "dth", "cable tv", "iptv", "dvb", "ott", "fast",
        "connected tv", "set top box", "tuner", "linear ad insertion",
        "trai", "mib", "broadcast regulation", "hbbtv", "5g broadcast", "d2m",
        "digital terrestrial transmission", "conditional access",
        "digital rights management",
    ],
    "AI Features": [
        "ai-powered", "generative ai", "genai", "ai capability",
        "ai tool", "ai update",
    ],
}


def assign_category(title, summary):
    text = (str(title) + " " + str(summary)).lower()
    scores = {cat: 0 for cat in CATEGORY_MATRIX}
    for category, keywords in CATEGORY_MATRIX.items():
        for kw in keywords:
            if kw in text:
                scores[category] += text.count(kw)
    best_category = max(scores, key=scores.get)
    if scores[best_category] == 0:
        return "Tech News"
    return best_category


# ==========================================
# --- USER-TAUGHT REGION CLASSIFICATION ---
# ==========================================
def normalize_region_label(value):
    candidate = str(value or "").strip().lower()
    if candidate == "local":
        return "Local"
    if candidate == "global":
        return "Global"
    return None


def normalize_region_keywords(value):
    if isinstance(value, list):
        raw_values = value
    else:
        raw_values = re.split(r"[,;\n]", str(value or ""))
    keywords = []
    for raw in raw_values:
        keyword = re.sub(r"\s+", " ", str(raw).strip().lower())
        if len(keyword) >= 2 and keyword not in keywords:
            keywords.append(keyword)
    return keywords[:20]


def get_region_learning_file_for_profile(profile: str):
    return REGION_LEARNING_FILES.get(profile, REGION_LEARNING_FILES[DEFAULT_PROFILE])


def load_region_learning(profile=DEFAULT_PROFILE):
    blank = {"Local": [], "Global": [], "corrections": []}
    learning_file = get_region_learning_file_for_profile(profile)
    if not os.path.exists(learning_file):
        return blank
    try:
        with open(learning_file, "r", encoding="utf-8") as f:
            stored = json.load(f)
        for region in ("Local", "Global"):
            blank[region] = normalize_region_keywords(stored.get(region, []))
        blank["corrections"] = stored.get("corrections", [])[-500:]
    except (json.JSONDecodeError, OSError, TypeError):
        pass
    return blank


def save_region_learning(data, profile=DEFAULT_PROFILE):
    destination = get_region_learning_file_for_profile(profile)
    temp_file = f"{destination}.{secrets.token_hex(6)}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp_file, destination)


def region_text_for_article(item):
    fields = [
        item.get("title", ""),
        item.get("master_summary", ""),
        item.get("summary", ""),
        item.get("snippet", ""),
        item.get("full_contents", ""),
        item.get("source", ""),
        " ".join(item.get("keywords_found", []) or []),
    ]
    return " ".join(str(field) for field in fields if field).lower()


def apply_learned_region(item, profile=DEFAULT_PROFILE):
    if not isinstance(item, dict):
        return item
    learned = load_region_learning(profile)
    title = str(item.get("title", "")).strip().lower()
    for correction in reversed(learned["corrections"]):
        if title and title == str(correction.get("title", "")).strip().lower():
            next_item = dict(item)
            next_item["region"] = correction["region"]
            next_item["region_basis"] = "User corrected"
            return next_item

    text = region_text_for_article(item)
    for region in ("Local", "Global"):
        matches = [keyword for keyword in learned[region] if keyword in text]
        if matches:
            next_item = dict(item)
            next_item["region"] = region
            next_item["region_basis"] = f"Learned keyword: {matches[0]}"
            return next_item
    return item


def apply_learned_regions(items, profile=DEFAULT_PROFILE):
    return [apply_learned_region(item, profile) for item in (items or [])]


# ==========================================
# --- HELPER: Robust Image Downloader ---
# ==========================================
EXPORT_IMAGE_MAX_BYTES = max(
    250_000, int(os.environ.get("EXPORT_IMAGE_MAX_BYTES", str(10 * 1024 * 1024)))
)
EXPORT_IMAGE_MAX_PIXELS = max(
    1_000_000, int(os.environ.get("EXPORT_IMAGE_MAX_PIXELS", "40000000"))
)


def download_image_for_export(url, add_border=False):
    if not url:
        return None
    try:
        current_url = assert_public_article_url(url)
        headers = {"User-Agent": "Mozilla/5.0"}
        for _ in range(5):
            response = requests.get(
                current_url,
                headers=headers,
                timeout=(5, 10),
                verify=tls_verify("ARTICLE_IMAGE_METADATA"),
                allow_redirects=False,
                stream=True,
            )
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location", "")
                if not location:
                    return None
                current_url = assert_public_article_url(urljoin(current_url, location))
                continue
            if response.status_code != 200:
                return None
            content_type = str(response.headers.get("content-type", "")).split(";", 1)[0].lower()
            if not content_type.startswith("image/"):
                return None
            body = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                body.extend(chunk)
                if len(body) > EXPORT_IMAGE_MAX_BYTES:
                    raise ValueError("Image exceeded the export download limit.")
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                img = Image.open(io.BytesIO(bytes(body)))
                width, height = img.size
                if width <= 0 or height <= 0 or width * height > EXPORT_IMAGE_MAX_PIXELS:
                    raise ValueError("Image dimensions exceeded the export safety limit.")
                img.load()
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            if add_border:
                img = ImageOps.expand(img, border=15, fill="black")
            out_stream = io.BytesIO()
            img.save(out_stream, format="PNG")
            out_stream.seek(0)
            return out_stream
    except Exception as e:
        print(f"   [IMG] Exception: {e}")
        return None
    return None


def sanitize_filename(filename: str) -> str:
    return Path(filename).name


def cleanup_job_files(*files):
    for f in files:
        try:
            if os.path.exists(f):
                os.remove(f)
        except Exception as e:
            print(f"Cleanup error for {f}: {e}")


# ==========================================
# BOUNCER HELPERS
# ==========================================
def normalize_bouncer_keywords(keywords_found):
    if isinstance(keywords_found, list):
        return ", ".join(str(keyword).strip() for keyword in keywords_found if str(keyword).strip())
    return str(keywords_found or "").strip()


def build_bouncer_text(title, summary, keywords_found=None):
    return (
        f"Title: {str(title or '').strip()}\n"
        f"Keywords: {normalize_bouncer_keywords(keywords_found)}\n"
        f"Summary: {str(summary or '').strip()}"
    )


def get_bouncer_not_interested_score(
    title,
    summary,
    keywords_found=None,
    profile=DEFAULT_PROFILE,
):
    model_for_profile = get_bouncer_model_for_profile(profile)
    if bouncer_embedder is None or model_for_profile is None:
        return None
    try:
        check_text = build_bouncer_text(title, summary, keywords_found)
        vector = bouncer_embedder.encode([check_text])
        if hasattr(model_for_profile, "predict_proba"):
            probabilities = model_for_profile.predict_proba(vector)[0]
            classes = list(getattr(model_for_profile, "classes_", []))
            for candidate in [0, "0", "not_interested", "not_intrested", "irrelevant", "drop", "dislike"]:
                if candidate in classes:
                    return float(probabilities[classes.index(candidate)])
            print(f"[BOUNCER:{profile}] Could not identify not_interested class: {classes}")
            return None
        prediction = model_for_profile.predict(vector)[0]
        return 1.0 if prediction in [0, "0", "not_interested", "not_intrested", "irrelevant", "drop", "dislike"] else 0.0
    except Exception as e:
        print(f"[BOUNCER:{profile}] Bouncer error: {e}")
        return None


def bouncer_decision(title, summary, keywords_found=None, profile=DEFAULT_PROFILE):
    score = get_bouncer_not_interested_score(title, summary, keywords_found, profile)
    if score is None:
        return {"keep": True, "decision": "keep", "score": None, "reason": f"bouncer_unavailable_{profile}"}
    if score >= BOUNCER_HARD_DROP_THRESHOLD:
        return {"keep": False, "decision": "drop", "score": round(score, 4), "reason": f"high_confidence_not_interested_{profile}"}
    if score >= BOUNCER_LOW_PRIORITY_THRESHOLD:
        return {"keep": True, "decision": "low_priority", "score": round(score, 4), "reason": f"medium_confidence_not_interested_{profile}"}
    return {"keep": True, "decision": "keep", "score": round(score, 4), "reason": f"likely_interesting_{profile}"}


def bouncer_check(title, summary, keywords_found=None, profile=DEFAULT_PROFILE):
    return bouncer_decision(title, summary, keywords_found, profile)["keep"]


def attach_bouncer_metadata(item, decision):
    item["bouncer_decision"] = decision.get("decision", "keep")
    item["bouncer_score"] = decision.get("score")
    item["bouncer_reason"] = decision.get("reason", "")
    return item


# ==========================================
# --- DATA MODELS ---
# ==========================================
class Source(BaseModel):
    name: str


class NewsItem(BaseModel):
    title: str
    master_summary: str
    summary_lead: Optional[str] = ""
    summary_points: List[str] = []
    ppt_summary: Optional[str] = ""
    snippet: Optional[str] = ""
    date: str
    link: str
    top_image: Optional[str] = None
    sources: List[Source] = []
    importance_score: int
    keywords_found: List[str] = []
    region: Optional[str] = "Global"
    full_contents: Optional[str] = ""
    selected_by: Optional[str] = None
    category: Optional[str] = "Tech News"
    why_it_matters: Optional[str] = ""
    article_intent: Optional[str] = ""
    summarized_by: Optional[str] = ""


class ExportRequest(BaseModel):
    items: List[NewsItem]
    filename: str = "SENSE_Brief.pptx"


class VotePayload(BaseModel):
    keywords: list
    summary: str
    vote: str
    title: Optional[str] = ""


# ==========================================
# --- NOT INTERESTED STORE ---
# ==========================================
def load_not_interested_store(request: Request = None):
    profile = get_active_profile_name(request)
    not_interested_file = get_not_interested_file_for_profile(profile)
    if not os.path.exists(not_interested_file):
        return []
    try:
        with open(not_interested_file, "r", encoding="utf-8") as f:
            store = json.load(f)
    except (json.JSONDecodeError, Exception):
        return []

    now = datetime.datetime.now()
    active = []
    expired_count = 0
    for item in store:
        try:
            rejected_at = datetime.datetime.strptime(
                item.get("rejected_at", ""), "%Y-%m-%d %H:%M:%S"
            )
            age_hours = (now - rejected_at).total_seconds() / 3600
            if age_hours <= NOT_INTERESTED_EXPIRY_HOURS:
                active.append(item)
            else:
                expired_count += 1
        except (ValueError, TypeError):
            active.append(item)

    if expired_count > 0:
        try:
            temp_file = f"{not_interested_file}.{secrets.token_hex(6)}.tmp"
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(active, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_file, not_interested_file)
            print(f"[NOT-INTERESTED:{profile}] Expired {expired_count} entries (>{NOT_INTERESTED_EXPIRY_HOURS}h old)")
        except Exception:
            pass

    return active


def save_not_interested_store(store, request: Request = None):
    profile = get_active_profile_name(request)
    destination = get_not_interested_file_for_profile(profile)
    temp_file = f"{destination}.{secrets.token_hex(6)}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp_file, destination)


def is_already_rejected(title, store):
    normalized_title = title.strip().lower()
    for item in store:
        if item.get("title", "").strip().lower() == normalized_title:
            return True
    return False


# ==========================================
# --- WORKFLOW HELPERS ---
# ==========================================
def load_workflow_store(request: Request = None):
    workflow_file = get_workflow_file_for_request(request)
    if not os.path.exists(workflow_file):
        return {"selected": [], "approved": []}
    try:
        with open(workflow_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {"selected": [], "approved": []}
        data.setdefault("selected", [])
        data.setdefault("approved", [])
        return data
    except Exception:
        return {"selected": [], "approved": []}


def save_workflow_store(data, request: Request = None):
    destination = get_workflow_file_for_request(request)
    temp_file = f"{destination}.{secrets.token_hex(6)}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp_file, destination)


def resolve_workflow_identities(store):
    """Render editable viewer names from stable protected viewer identifiers."""
    profiles = load_viewer_profiles()
    resolved = {"selected": [], "approved": []}
    for list_name in ("selected", "approved"):
        for raw_item in store.get(list_name, []):
            item = dict(raw_item)
            selected_key = str(item.get("selected_by_id", "")).strip()
            approved_key = str(item.get("approved_by_id", "")).strip()
            if selected_key and selected_key in profiles:
                item["selected_by"] = profiles[selected_key].get("display_name") or item.get("selected_by")
            if approved_key and approved_key in profiles:
                item["approved_by"] = profiles[approved_key].get("display_name") or item.get("approved_by")
            resolved[list_name].append(item)
    return resolved


def refresh_workflow_identity(viewer_key, previous_name, display_name):
    """Keep legacy copied names compatible while stable IDs become canonical."""
    with workflow_lock:
        for workflow_file in set(WORKFLOW_FILES.values()):
            if not os.path.exists(workflow_file):
                continue
            try:
                with open(workflow_file, "r", encoding="utf-8") as handle:
                    store = json.load(handle)
                changed = False
                for list_name in ("selected", "approved"):
                    for item in store.get(list_name, []):
                        selected_matches = (
                            item.get("selected_by_id") == viewer_key
                            or (
                                previous_name
                                and str(item.get("selected_by", "")).casefold()
                                == str(previous_name).casefold()
                            )
                        )
                        approved_matches = (
                            item.get("approved_by_id") == viewer_key
                            or (
                                previous_name
                                and str(item.get("approved_by", "")).casefold()
                                == str(previous_name).casefold()
                            )
                        )
                        if selected_matches:
                            item["selected_by_id"] = viewer_key
                            item["selected_by"] = display_name
                            changed = True
                        if approved_matches:
                            item["approved_by_id"] = viewer_key
                            item["approved_by"] = display_name
                            changed = True
                if changed:
                    temp_file = f"{workflow_file}.{secrets.token_hex(6)}.tmp"
                    with open(temp_file, "w", encoding="utf-8") as handle:
                        json.dump(store, handle, indent=4, ensure_ascii=False)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(temp_file, workflow_file)
            except Exception as error:
                print(f"[IDENTITY] Could not refresh {workflow_file}: {error}", flush=True)


# ==========================================
# --- DROPPED ARTICLES DATA ---
# ==========================================
def log_dropped_article(title, summary, keywords_found, bouncer_info=None, profile=DEFAULT_PROFILE, article=None):
    dropped_file = os.path.join(ROOT_DIR, "dropped_articles.json")
    bouncer_info = bouncer_info or {}
    article = dict(article or {})
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    new_entry = {
        "id": secrets.token_hex(12),
        "timestamp": timestamp,
        "updated_at": timestamp,
        "status": "dropped",
        "profile": profile,
        "title": title,
        "keyword": keywords_found if keywords_found else [title[:50]],
        "keywords_found": keywords_found if keywords_found else [],
        "summary": summary,
        "source": article.get("source", "Unknown"),
        "link": article.get("link") or article.get("url") or "",
        "date": article.get("date", ""),
        "top_image": article.get("top_image", ""),
        "full_contents": article.get("full_contents") or article.get("full_content") or summary,
        "sources": article.get("sources", []),
        "label": "not_interested",
        "bouncer_decision": bouncer_info.get("decision", "drop"),
        "bouncer_score": bouncer_info.get("score"),
        "bouncer_reason": bouncer_info.get("reason", ""),
        "bouncer_stage": article.get("bouncer_stage", "unknown"),
        "restore_eligible": bool(article.get("link") or article.get("url")),
        "stage_history": [{
            "timestamp": timestamp,
            "stage": article.get("bouncer_stage", "unknown"),
            "reason": bouncer_info.get("reason", ""),
        }],
    }
    with dropped_lock:
        dropped = []
        if os.path.exists(dropped_file):
            try:
                with open(dropped_file, "r", encoding="utf-8") as f:
                    dropped = json.load(f)
            except Exception:
                dropped = []
        normalized_link = str(new_entry.get("link", "")).strip().lower()
        normalized_title = str(title or "").strip().casefold()
        existing = next(
            (
                entry for entry in dropped
                if entry.get("profile", DEFAULT_PROFILE) == profile
                and (
                    (normalized_link and str(entry.get("link", "")).strip().lower() == normalized_link)
                    or str(entry.get("title", "")).strip().casefold() == normalized_title
                )
            ),
            None,
        )
        if existing:
            history = list(existing.get("stage_history", []))
            history.extend(new_entry["stage_history"])
            preserved_id = existing.get("id") or new_entry["id"]
            existing.update(new_entry)
            existing["id"] = preserved_id
            existing["stage_history"] = history[-25:]
            existing["status"] = "dropped"
        else:
            dropped.append(new_entry)
        dropped = dropped[-500:]
        with open(dropped_file, "w", encoding="utf-8") as f:
            json.dump(dropped, f, indent=4, ensure_ascii=False)


# ==========================================
# TRAINING AND FILTER HELPERS
# ==========================================
def get_bouncer_summary_from_item(item):
    parts = []
    for key in ["master_summary", "summary", "snippet", "full_content", "full_contents"]:
        text = str(item.get(key, "") or "").strip()
        if text and text not in parts:
            parts.append(text)
    return (" ".join(parts).strip() or str(item.get("title", "")).strip())[:2500]


def pipeline_cache_key(item, *, include_sources=False):
    links = []
    if include_sources:
        for source in item.get("sources", []) or []:
            if isinstance(source, dict):
                links.append(str(source.get("link") or source.get("url") or ""))
    identity = "|".join(
        [
            str(item.get("canonical_link") or item.get("link") or "").strip().lower(),
            str(item.get("title") or "").strip().casefold(),
            str(item.get("date") or "").strip(),
            "|".join(sorted(link.strip().lower() for link in links if link.strip())),
            hashlib.sha256(
                str(
                    item.get("full_contents")
                    or item.get("summary_input")
                    or ""
                )[:20000].encode("utf-8")
            ).hexdigest()
            if include_sources
            else "",
        ]
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def cache_success(store, key, item):
    def update(values):
        values = values if isinstance(values, dict) else {}
        values[key] = dict(item)
        while len(values) > SAMSUNG_CACHE_MAX_ITEMS:
            values.pop(next(iter(values)))
        return values

    store.update(update)


CHAT_SUMMARY_CACHE_FIELDS = {
    "title",
    "summary",
    "summary_lead",
    "summary_points",
    "key_points",
    "master_summary",
    "ppt_summary",
    "why_it_matters",
    "why_matters",
    "attention_hook",
    "what_changed",
    "why_now",
    "watch_next",
    "hook_type",
    "hook_source",
    "hook_grounded",
    "article_intent",
    "category",
    "region",
    "importance_score",
    "chat_summary_status",
    "summarized_by",
    "summary_format",
    "chat_model_id",
}


def chat_summary_cache_payload(item):
    """Cache generated fields only, never a private or source article body."""

    return {
        key: value
        for key, value in dict(item or {}).items()
        if key in CHAT_SUMMARY_CACHE_FIELDS
    }


def keyword_terms(keywords):
    if isinstance(keywords, str):
        values = keywords.split(",")
    else:
        values = keywords or []
    return [
        str(value).strip()
        for value in values
        if str(value).strip()
    ]


def matched_pipeline_keywords(item, keywords):
    text = " ".join(
        str(item.get(key) or "")
        for key in (
            "title",
            "full_contents",
            "web_search_content",
            "summary_input",
            "summary",
            "snippet",
        )
    )
    matches = []
    for keyword in keyword_terms(keywords):
        if re.search(
            r"(?<!\w)" + re.escape(keyword) + r"(?!\w)",
            text,
            flags=re.IGNORECASE,
        ):
            matches.append(keyword)
    return matches


class WebSearchRuntimeFailure(RuntimeError):
    """Legacy compatibility signal; item-level fallback now avoids full retries."""


def _has_usable_article_text(item: dict) -> bool:
    text = str(
        item.get("full_contents")
        or item.get("full_content")
        or item.get("summary_input")
        or item.get("master_summary")
        or item.get("snippet")
        or ""
    ).strip()
    return len(text) >= 200


def targeted_local_extract_article(item: dict, *, reason: str) -> dict:
    """Recover one candidate without repeating discovery or other articles."""

    original = dict(item or {})
    if _has_usable_article_text(original):
        return {
            **original,
            "enrichment_status": "local_fallback",
            "extracted_by": "existing_scrapy_content",
            "enrichment_fallback_reason": reason,
        }
    url = str(
        original.get("canonical_link")
        or original.get("link")
        or original.get("url")
        or ""
    ).strip()
    if not url:
        raise RuntimeError("Candidate has no recoverable article URL.")
    extracted = fetch_personal_article(url)
    preserved = {
        key: original.get(key)
        for key in (
            "id",
            "profile",
            "legacy_profile",
            "vertical",
            "verticals",
            "audiences",
            "keywords_found",
            "discovered_at",
        )
        if original.get(key) not in (None, "", [], {})
    }
    # Local extraction must not replace an authenticated official newsroom
    # publisher label with a generic hostname.
    if original.get("samsung_official_newsroom") and original.get("source"):
        preserved["source"] = original["source"]
    return {
        **original,
        **extracted,
        **preserved,
        "enrichment_status": "local_fallback",
        "extracted_by": "targeted_local_extraction",
        "enrichment_fallback_reason": reason,
    }


def _record_pipeline_accounting(profile: str, accounting: dict) -> None:
    snapshot = dict(accounting)
    snapshot["updated_at"] = datetime.datetime.now(
        datetime.timezone.utc
    ).isoformat(timespec="seconds")
    with pipeline_accounting_lock:
        LAST_PIPELINE_ACCOUNTING[profile] = snapshot


def _log_pipeline_progress(profile, stage, done, total, started, *, force=False, **counts):
    """Flush real cumulative outcomes; never include tokens or article bodies."""
    if not (force or done == 1 or done == total or done % PIPELINE_PROGRESS_EVERY == 0):
        return
    elapsed = max(0.0, time.monotonic() - started)
    percent = 100 * done / total if total else 100.0
    fields = " | ".join(f"{key.replace('_', ' ')}: {value}" for key, value in counts.items())
    print(
        f"[PIPELINE:{profile}] [{stage}] {done}/{total} ({percent:.1f}%)"
        f" | {fields} | elapsed: {elapsed:.1f}s",
        flush=True,
    )


def run_bouncer_filter_on_items(items, profile=DEFAULT_PROFILE, stage="raw"):
    filtered_items = []
    dropped_count = 0
    low_priority_count = 0
    source_items = items if isinstance(items, list) else []
    started = time.monotonic()
    for index, item in enumerate(source_items, 1):
        decision = bouncer_decision(
            item.get("title", ""),
            get_bouncer_summary_from_item(item),
            item.get("keywords_found", []),
            profile,
        )
        if decision["keep"]:
            item["profile"] = profile
            item["bouncer_profile"] = profile
            item["bouncer_stage"] = stage
            item["bouncer_decision"] = decision["decision"]
            item["bouncer_score"] = decision["score"]
            item["bouncer_reason"] = decision["reason"]
            filtered_items.append(item)
            if decision["decision"] == "low_priority":
                low_priority_count += 1
        else:
            dropped_count += 1
            item["bouncer_profile"] = profile
            item["bouncer_stage"] = stage
            log_dropped_article(
                item.get("title", ""),
                get_bouncer_summary_from_item(item),
                item.get("keywords_found", []),
                decision,
                profile,
                item,
            )
        if stage.startswith("scheduler"):
            _log_pipeline_progress(
                profile, "Gatekeeper " + stage, index, len(source_items), started,
                kept=len(filtered_items), low_priority=low_priority_count,
                dropped=dropped_count,
            )
    return filtered_items, dropped_count, low_priority_count


def enrich_raw_articles(
    items,
    keywords,
    profile=DEFAULT_PROFILE,
    use_web_search=None,
    raise_on_service_failure=False,
    local_workers=1,
):
    """Use Samsung Web Search as the article extraction stage when configured."""

    source_items = list(items or [])
    enabled = (
        WEB_SEARCH_ENRICHMENT_ENABLED
        if use_web_search is None
        else bool(use_web_search)
    )
    if not enabled:
        return source_items
    if enrich_article_with_web_search is None:
        message = "Samsung Web Search adapter is unavailable"
        if WEB_SEARCH_REQUIRE_SUCCESS:
            raise RuntimeError(message)
        print(f"[PIPELINE:{profile}] {message}; keeping crawler content.", flush=True)
        return source_items

    limit = min(WEB_SEARCH_MAX_ENRICH_PER_RUN or len(source_items), len(source_items))
    output = []
    fallback_jobs = []
    successful = 0
    rejected_for_keywords = 0
    service_failures = 0
    fallback_count = 0
    overflow_count = max(0, len(source_items) - limit)
    cached_hits = 0
    explicit_errors = 0
    web_attempts = 0
    api_successes = 0
    degraded = False
    started = time.monotonic()
    fallback_log_lock = threading.Lock()
    fallback_completed = 0
    fallback_successes = 0
    fallback_failures = 0
    cached_values = WEB_SEARCH_CACHE.read()
    if not isinstance(cached_values, dict):
        cached_values = {}
    print(
        f"[PIPELINE:{profile}] Discovered: {len(source_items)}\n"
        f"[PIPELINE:{profile}] Web Search budget: {limit}",
        flush=True,
    )
    def extract_fallback(job):
        nonlocal fallback_completed, fallback_successes, fallback_failures
        index, item, reason = job
        extracted = None
        failure = None
        try:
            extracted = targeted_local_extract_article(item, reason=reason)
        except Exception as error:
            failure = error
            print(
                f"[PIPELINE:{profile}] Targeted local extraction failed for "
                f"'{str(item.get('title') or item.get('link') or '')[:70]}': "
                f"{type(error).__name__}: {error}",
                flush=True,
            )
        with fallback_log_lock:
            fallback_completed += 1
            fallback_successes += int(failure is None)
            fallback_failures += int(failure is not None)
            if local_workers > 1:
                _log_pipeline_progress(
                    profile, "Local extraction", fallback_completed, len(fallback_jobs),
                    fallback_started, recovered=fallback_successes, failed=fallback_failures,
                )
        return index, extracted, failure

    def accept_fallback(result):
        nonlocal fallback_count, explicit_errors
        index, extracted, error = result
        if error is None:
            output.append((index, extracted))
            fallback_count += 1
        else:
            explicit_errors += 1

    def queue_fallback(index, item, reason):
        job = (index, item, reason)
        if local_workers <= 1:
            accept_fallback(extract_fallback(job))
        else:
            fallback_jobs.append(job)

    def report_web_progress(index):
        _log_pipeline_progress(
            profile, "Web Search", index + 1, len(source_items), started,
            api_attempts=web_attempts, api_success=api_successes,
            cache_hits=cached_hits, api_failed=service_failures,
            retained=successful + fallback_count,
            keyword_rejected=rejected_for_keywords, fallback_pending=len(fallback_jobs),
            local_recovered=fallback_count, local_failed=explicit_errors,
        )

    for index, item in enumerate(source_items):
        if index >= limit or degraded:
            reason = "web_search_overflow" if index >= limit else "web_search_runtime_degraded"
            queue_fallback(index, item, reason)
            report_web_progress(index)
            continue
        cache_key = pipeline_cache_key(item)
        cached = cached_values.get(cache_key)
        if isinstance(cached, dict):
            enriched = dict(cached)
            if item.get("samsung_official_newsroom"):
                # URL-keyed cached enrichments may predate the new newsroom
                # catalog; restore the current registry's source identity.
                for key in (
                    "source", "source_id", "samsung_official_newsroom",
                    "newsroom_type", "newsroom_region", "newsroom_country",
                    "newsroom_language", "newsroom_business",
                ):
                    if key in item:
                        enriched[key] = item[key]
                if item.get("source"):
                    enriched["sources"] = [{
                        "name": item["source"],
                        "link": enriched.get("link") or item.get("link") or "",
                        "date": enriched.get("date") or item.get("date") or "",
                    }]
            enriched["enrichment_cache"] = "hit"
            cached_hits += 1
        else:
            web_attempts += 1
            try:
                enriched = enrich_article_with_web_search(item, keywords=keywords)
            except Exception as error:
                enriched = {
                    **item,
                    "enrichment_status": "failed",
                    "enrichment_error": f"{type(error).__name__}: {error}"[:500],
                }
            if enriched.get("enrichment_status") == "success":
                api_successes += 1
                cache_success(WEB_SEARCH_CACHE, cache_key, enriched)
                enriched["enrichment_cache"] = "miss"
        if enriched.get("enrichment_status") == "success":
            matches = matched_pipeline_keywords(enriched, keywords)
            enriched["keywords_found"] = matches
            official_source = bool(item.get("samsung_official_newsroom"))
            if official_source and not matches:
                # The URL was already verified against the exact source by
                # Web Search; non-English official news is not required to
                # contain English discovery keywords.
                enriched["official_samsung_source_match"] = True
            if WEB_SEARCH_REQUIRE_KEYWORD_MATCH and not matches and not official_source:
                rejected_for_keywords += 1
                enriched["enrichment_status"] = "rejected_keyword_mismatch"
                print(
                    f"[PIPELINE:{profile}] Web Search content did not match "
                    f"profile keywords: {item.get('title', '')[:70]}",
                    flush=True,
                )
                # Keyword validation is an intentional product rejection, not
                # a provider failure and therefore does not trigger fallback.
            else:
                successful += 1
                output.append((index, enriched))
        else:
            service_failures += 1
            queue_fallback(index, item, "web_search_request_failed")
            if (
                web_attempts >= WEB_SEARCH_DEGRADE_MIN_ATTEMPTS
                and service_failures / max(1, web_attempts)
                >= WEB_SEARCH_DEGRADE_FAILURE_RATIO
            ):
                degraded = True
                print(
                    f"[PIPELINE:{profile}] Web Search degraded after "
                    f"{service_failures}/{web_attempts} request failures; remaining "
                    "candidates will use targeted local extraction.",
                    flush=True,
                )
        report_web_progress(index)
        if index + 1 < min(limit, len(source_items)) and WEB_SEARCH_ENRICH_DELAY_SECONDS:
            time.sleep(WEB_SEARCH_ENRICH_DELAY_SECONDS)
    fallback_started = time.monotonic()
    if fallback_jobs:
        print(f"[PIPELINE:{profile}] Local extraction starting: {len(fallback_jobs)} candidates.", flush=True)
    for result in ordered_parallel_map(extract_fallback, fallback_jobs, local_workers):
        accept_fallback(result)
    output = [item for _, item in sorted(output, key=lambda pair: pair[0])]
    accounted = len(output) + rejected_for_keywords + explicit_errors
    accounting = {
        "discovered": len(source_items),
        "web_search_budget": limit,
        "web_search_success": successful,
        "web_search_api_attempts": web_attempts,
        "web_search_api_success": api_successes,
        "web_search_failures": service_failures,
        "targeted_local_fallback": fallback_count,
        "web_search_overflow": overflow_count,
        "cached_hits": cached_hits,
        "keyword_rejected": rejected_for_keywords,
        "explicit_errors": explicit_errors,
        "final_retained_before_bouncer": len(output),
        "accounted": accounted,
    }
    _record_pipeline_accounting(profile, accounting)
    print(
        f"[PIPELINE:{profile}] Web Search retained after keyword validation: {successful}\n"
        f"[PIPELINE:{profile}] Web Search API calls: {web_attempts}; successful: {api_successes}; failed: {service_failures}\n"
        f"[PIPELINE:{profile}] Targeted local fallback: {fallback_count}\n"
        f"[PIPELINE:{profile}] Overflow local extraction: {overflow_count}\n"
        f"[PIPELINE:{profile}] Cached hits: {cached_hits}\n"
        f"[PIPELINE:{profile}] Keyword rejected: {rejected_for_keywords}\n"
        f"[PIPELINE:{profile}] Explicitly errored: {explicit_errors}\n"
        f"[PIPELINE:{profile}] Candidate accounting: {accounted}/{len(source_items)}",
        flush=True,
    )
    if accounted != len(source_items):
        raise RuntimeError(
            f"Pipeline accounting invariant failed: {accounted}/"
            f"{len(source_items)} candidates accounted for."
        )
    return output


def structure_summary_for_dossier(item, summarized_by="local_bart"):
    """Normalize any local summary into the same lead-plus-bullets UI contract."""

    output = dict(item or {})
    summary = str(
        output.get("master_summary")
        or output.get("summary")
        or output.get("snippet")
        or ""
    ).strip()
    content = str(
        output.get("full_contents")
        or output.get("full_content")
        or output.get("summary_input")
        or summary
    ).strip()
    summary_sentences = [
        part.strip()
        for part in re.split(r"(?<=[.!?])\s+", summary)
        if len(part.strip()) >= 12
    ]
    lead_parts = summary_sentences[:2] or ([summary] if summary else [])
    lead = " ".join(lead_parts).strip()
    candidates = summary_sentences[2:]
    candidates.extend(
        part.strip()
        for part in re.split(r"(?<=[.!?])\s+", content)
        if len(part.strip()) >= 24
    )
    points = []
    seen = {part.casefold() for part in lead_parts}
    for candidate in candidates:
        normalized = re.sub(r"\s+", " ", candidate).strip()
        key = normalized.casefold()
        if key and key not in seen:
            seen.add(key)
            points.append(normalized)
        if len(points) >= 5:
            break
    if not points and lead:
        points = [lead]
    output["summary"] = lead or summary
    output["summary_lead"] = lead or summary
    output["summary_points"] = points
    output["key_points"] = points
    output["master_summary"] = " ".join(
        [lead or summary, *[f"• {point}" for point in points]]
    ).strip()
    output["summary_format"] = "lead_and_bullets"
    output["summarized_by"] = summarized_by
    return output


def apply_local_bart_fallback(items, profile=DEFAULT_PROFILE):
    """Generate local BART summaries after Chat preflight or request failure."""

    source_items = [dict(item) for item in (items or [])]
    if not source_items:
        return []
    print(
        f"[PIPELINE:{profile}] LOCAL FALLBACK: loading BART to summarize "
        f"{len(source_items)} article(s).",
        flush=True,
    )
    try:
        from news_scrapper.semantic_clustering import MinimalSemanticEngine

        engine = MinimalSemanticEngine(load_summarizer=True)
        for index, item in enumerate(source_items, 1):
            content = str(
                item.get("full_contents")
                or item.get("full_content")
                or item.get("summary_input")
                or item.get("master_summary")
                or item.get("snippet")
                or ""
            ).strip()
            if content:
                bart_summary = engine.generate_dynamic_summary([content[:12000]])
                if bart_summary:
                    item["master_summary"] = bart_summary
                    item["summary"] = bart_summary
                    item["ppt_summary"] = engine.generate_ppt_summary([content[:12000]])
            source_items[index - 1] = structure_summary_for_dossier(
                item, "local_bart"
            )
            print(
                f"[PIPELINE:{profile}] BART fallback {index}/"
                f"{len(source_items)}: {item.get('title', '')[:70]}",
                flush=True,
            )
    except Exception as error:
        print(
            f"[PIPELINE:{profile}] BART fallback failed: "
            f"{type(error).__name__}: {error}. Using deterministic structured "
            "extractive summaries so the dossier remains readable.",
            flush=True,
        )
        source_items = [
            structure_summary_for_dossier(item, "local_extractive")
            for item in source_items
        ]
    return source_items


def enrich_final_articles(items, profile=DEFAULT_PROFILE, use_chat=None, local_workers=1):
    """Add secure image metadata and optional Samsung Chat final summaries."""

    output = []
    chat_enabled = (
        FINAL_CHAT_SUMMARY_ENABLED if use_chat is None else bool(use_chat)
    )
    chat_limit = FINAL_CHAT_SUMMARY_MAX_ARTICLES or len(items or [])
    if chat_enabled and summarize_article_with_chat is None:
        chat_limit = 0
    chat_fallback_indices = []
    chat_successes = 0
    chat_api_attempts = 0
    chat_api_successes = 0
    chat_cache_hits = 0
    chat_failures = 0
    metadata_failures = 0
    source_items = list(items or [])
    metadata_started = time.monotonic()
    metadata_lock = threading.Lock()
    metadata_done = 0
    metadata_status_counts = {}

    def extract_metadata(original):
        nonlocal metadata_done
        item = dict(original)
        failed = False
        if enrich_article_image_metadata is not None:
            try:
                item = enrich_article_image_metadata(item)
            except Exception as error:
                failed = True
                item["metadata_status"] = "failed"
                item["metadata_error"] = f"{type(error).__name__}: {error}"[:500]
                print(
                    f"[PIPELINE:{profile}] Image/metadata failed for "
                    f"'{item.get('title', '')[:70]}'; retaining the article.",
                    flush=True,
                )
        with metadata_lock:
            metadata_done += 1
            status = "failed" if failed else item.get("image_metadata_status") or "unreported"
            metadata_status_counts[status] = metadata_status_counts.get(status, 0) + 1
            _log_pipeline_progress(
                profile, "Image metadata", metadata_done, len(source_items), metadata_started,
                fetched=metadata_status_counts.get("success", 0),
                already_present=metadata_status_counts.get("already_present", 0),
                failed=metadata_status_counts.get("failed", 0),
                other=metadata_done - sum(metadata_status_counts.get(key, 0)
                    for key in ("success", "already_present", "failed")),
            )
        return item, failed

    print(f"[PIPELINE:{profile}] Image metadata starting: {len(source_items)} articles.", flush=True)
    # The metadata adapter only updates image fields; a bounded prefetch
    # lets later image requests overlap with Chat's independent quota.
    # Keep input ordering and the existing Chat/cache/fallback contract.
    with ordered_prefetch(extract_metadata, source_items, local_workers) as metadata_results:
        chat_started = time.monotonic()
        if chat_enabled:
            print(f"[PIPELINE:{profile}] Samsung Chat starting: {len(source_items)} articles; budget: {min(chat_limit, len(source_items))}.", flush=True)
        for index, (item, failed) in enumerate(metadata_results):
            metadata_failures += int(failed or item.get("image_metadata_status") == "failed")
            if chat_enabled and summarize_article_with_chat is not None and index < chat_limit:
                # Version only the Chat cache: old generic impact text must not
                # bypass the enterprise-wide prompt; Web Search cache is unchanged.
                cache_key = "samsung-impact-v2:" + pipeline_cache_key(item, include_sources=True)
                cached_values = CHAT_SUMMARY_CACHE.read()
                cached = (
                    cached_values.get(cache_key)
                    if isinstance(cached_values, dict)
                    else None
                )
                if isinstance(cached, dict):
                    # Preserve this request's identity, source, full text and
                    # private-scope metadata. The cache only supplies generated
                    # summary fields for matching article content.
                    item.update(chat_summary_cache_payload(cached))
                    item["chat_summary_cache"] = "hit"
                    chat_cache_hits += 1
                else:
                    chat_api_attempts += 1
                    try:
                        summarized = summarize_article_with_chat(item)
                    except Exception as error:
                        summarized = {
                            **item,
                            "chat_summary_status": "failed",
                            "chat_summary_error": f"{type(error).__name__}: {error}"[:500],
                        }
                    if summarized.get("chat_summary_status") == "success":
                        chat_api_successes += 1
                        cache_success(
                            CHAT_SUMMARY_CACHE,
                            cache_key,
                            chat_summary_cache_payload(summarized),
                        )
                    item = summarized
                    item["chat_summary_cache"] = "miss"
                if item.get("chat_summary_status") != "success":
                    chat_failures += 1
                    print(
                        f"[PIPELINE:{profile}] Samsung Chat failed for "
                        f"'{item.get('title', '')[:70]}': "
                        f"{item.get('chat_summary_error', 'unknown failure')}. "
                        "Queued for local BART fallback.",
                        flush=True,
                    )
                    chat_fallback_indices.append(len(output))
                else:
                    chat_successes += 1
            elif chat_enabled and index >= chat_limit:
                # Fast clustering intentionally omitted local summarization because
                # Chat owned the stage. Items beyond the configured Chat budget
                # therefore require explicit local completion.
                chat_fallback_indices.append(len(output))
                item["chat_summary_status"] = "budget_local_fallback"
            output.append(item)
            if chat_enabled:
                _log_pipeline_progress(
                    profile, "Samsung Chat", index + 1, len(source_items), chat_started,
                    api_attempts=chat_api_attempts, api_success=chat_api_successes,
                    cache_hits=chat_cache_hits, failed=chat_failures,
                    completed=chat_successes, fallback_pending=len(chat_fallback_indices),
                )
                if index + 1 < min(chat_limit, len(source_items)) and FINAL_CHAT_SUMMARY_DELAY_SECONDS:
                    time.sleep(FINAL_CHAT_SUMMARY_DELAY_SECONDS)
    if not chat_enabled:
        return [
            structure_summary_for_dossier(item, "local_bart")
            for item in output
        ]
    if chat_fallback_indices:
        print(f"[PIPELINE:{profile}] Local summary fallback starting: {len(chat_fallback_indices)} articles.", flush=True)
        fallback_items = apply_local_bart_fallback(
            [output[index] for index in chat_fallback_indices],
            profile,
        )
        for index, fallback in zip(chat_fallback_indices, fallback_items):
            fallback["chat_summary_status"] = "fallback"
            output[index] = fallback
    print(
        f"[PIPELINE:{profile}] Chat eligible: {min(chat_limit, len(output))}; "
        f"success: {chat_successes}; API attempts: {chat_api_attempts}; "
        f"API successful: {chat_api_successes}; cache hits: {chat_cache_hits}; "
        f"failed: {chat_failures}; local fallback: "
        f"{len(chat_fallback_indices)}; metadata failures: {metadata_failures}; "
        f"final retained: {len(output)}",
        flush=True,
    )
    return output


PERSONAL_BRIEFING_STORE = JsonStore(Path(VIEWER_BRIEFING_FILE), dict)
PRIVATE_VIEWER_CLAIMS = JsonStore(Path(VIEWER_IDENTITY_CLAIMS_FILE), dict)
PERSONALIZATION_SERVICE = PersonalizationService(
    Path(VIEWER_PERSONALIZATION_FILE),
    window_days=30,
)
PERSONAL_BRIEFING_MAX_URLS = max(
    1, min(50, int(os.environ.get("PERSONAL_BRIEFING_MAX_URLS", "20")))
)
PERSONAL_BRIEFING_FETCH_TIMEOUT = max(
    5, int(os.environ.get("PERSONAL_BRIEFING_FETCH_TIMEOUT", "30"))
)
PERSONAL_BRIEFING_MAX_BYTES = max(
    250_000, int(os.environ.get("PERSONAL_BRIEFING_MAX_BYTES", "5000000"))
)


def canonical_personal_url(value):
    try:
        return canonical_public_http_url(value)
    except ValueError:
        return ""


def assert_public_article_url(value):
    try:
        return assert_public_http_url(value)
    except ValueError as error:
        raise ValueError(str(error).replace("hostname", "article hostname")) from error


def fetch_personal_article(url):
    current_url = assert_public_article_url(url)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/124 Safari/537.36"
        )
    }
    for _ in range(5):
        response = requests.get(
            current_url,
            headers=headers,
            timeout=PERSONAL_BRIEFING_FETCH_TIMEOUT,
            verify=tls_verify("PERSONAL_BRIEFING"),
            allow_redirects=False,
            stream=True,
        )
        if response.status_code in {301, 302, 303, 307, 308}:
            location = response.headers.get("location", "")
            if not location:
                raise RuntimeError("Article redirect did not provide a destination.")
            current_url = assert_public_article_url(urljoin(current_url, location))
            continue
        if response.status_code >= 400:
            raise RuntimeError(f"Article server returned HTTP {response.status_code}.")
        content_type = str(response.headers.get("content-type", "")).lower()
        if content_type and "html" not in content_type:
            raise RuntimeError("The submitted URL is not an HTML article.")
        body = bytearray()
        for chunk in response.iter_content(chunk_size=64 * 1024):
            body.extend(chunk)
            if len(body) > PERSONAL_BRIEFING_MAX_BYTES:
                raise RuntimeError("Article response exceeded the safe download limit.")
        html = bytes(body).decode(response.encoding or "utf-8", errors="replace")
        article = Article(url=current_url)
        article.set_html(html)
        article.parse()
        text = re.sub(r"\s+", " ", str(article.text or "")).strip()
        if len(text) < 200:
            raise RuntimeError("Could not extract enough readable article text.")
        published = article.publish_date
        return {
            "title": str(article.title or urlsplit(current_url).hostname).strip(),
            "link": current_url,
            "canonical_link": current_url,
            "source": urlsplit(current_url).hostname.removeprefix("www."),
            "date": (
                published.isoformat()
                if hasattr(published, "isoformat")
                else datetime.date.today().isoformat()
            ),
            "top_image": str(article.top_image or "").strip(),
            "full_contents": text,
            "summary_input": text,
            "snippet": text[:1000],
            "master_summary": text[:1500],
            "sources": [
                {
                    "name": urlsplit(current_url).hostname.removeprefix("www."),
                    "link": current_url,
                }
            ],
            "source_count": 1,
            "origin": "personal_briefing",
        }
    raise RuntimeError("Article redirected too many times.")


def update_personal_briefing_job(viewer_key, profile, job_id, **changes):
    def updater(store):
        viewer = store.setdefault(viewer_key, {})
        jobs = viewer.setdefault(profile, [])
        for job in jobs:
            if job.get("id") == job_id:
                job.update(changes)
                job["updated_at"] = datetime.datetime.now().isoformat(
                    timespec="seconds"
                )
                break
        return store

    with viewer_briefing_lock:
        return PERSONAL_BRIEFING_STORE.update(updater)


def cluster_personal_briefing_article(viewer_key, profile, item):
    """Attach private, viewer-scoped semantic relationship metadata.

    Personal submissions are never merged into the shared briefing. Related
    submissions are only grouped inside the current viewer/profile namespace.
    If MiniLM is unavailable, every article remains a safe singleton.
    """

    store = PERSONAL_BRIEFING_STORE.read()
    jobs = store.get(viewer_key, {}).get(profile, [])
    existing = [
        dict(job["article"])
        for job in jobs
        if job.get("status") == "complete" and isinstance(job.get("article"), dict)
    ]
    articles = [*existing, dict(item)]
    if len(articles) < 2:
        item["personal_cluster_id"] = f"personal-cluster-{item['id']}"
        item["related_private_count"] = 0
        return item

    try:
        from news_scrapper.semantic_clustering import MinimalSemanticEngine

        clusters = MinimalSemanticEngine().semantic_cluster(articles)
    except Exception as error:
        print(
            f"[PERSONAL:{profile}] Semantic grouping unavailable: "
            f"{type(error).__name__}: {error}",
            flush=True,
        )
        clusters = [[article] for article in articles]

    cluster_updates = {}
    for cluster in clusters:
        member_ids = sorted(str(article.get("id") or "") for article in cluster)
        cluster_id = "personal-cluster-" + hashlib.sha256(
            "|".join(member_ids).encode("utf-8")
        ).hexdigest()[:16]
        for article in cluster:
            article_id = str(article.get("id") or "")
            cluster_updates[article_id] = {
                "personal_cluster_id": cluster_id,
                "related_private_count": max(0, len(cluster) - 1),
            }

    current_id = str(item.get("id") or "")
    item.update(cluster_updates.get(current_id, {}))

    def updater(current_store):
        viewer_jobs = current_store.setdefault(viewer_key, {}).setdefault(profile, [])
        for job in viewer_jobs:
            article = job.get("article")
            if isinstance(article, dict):
                article.update(cluster_updates.get(str(article.get("id") or ""), {}))
        return current_store

    with viewer_briefing_lock:
        PERSONAL_BRIEFING_STORE.update(updater)
    return item


def process_personal_briefing_job(viewer_key, profile, job_id, url):
    try:
        update_personal_briefing_job(
            viewer_key,
            profile,
            job_id,
            status="processing",
            stage="extracting",
            progress=18,
            message="Opening the article and extracting its story.",
        )
        seed = {
            "title": url,
            "link": url,
            "canonical_link": url,
            "source": urlsplit(url).hostname.removeprefix("www."),
            "origin": "personal_briefing",
        }
        capabilities = resolve_pipeline_capabilities()
        item = None
        extraction_engine = "targeted_scrapy_fallback"
        if capabilities.get("web_search") and enrich_article_with_web_search:
            update_personal_briefing_job(
                viewer_key,
                profile,
                job_id,
                stage="web_search",
                progress=30,
                message="Samsung Web Search is reading the exact article.",
            )
            enriched = enrich_article_with_web_search(seed, keywords=[])
            if enriched.get("enrichment_status") == "success":
                item = enriched
                extraction_engine = "samsung_web_search"
        if item is None:
            update_personal_briefing_job(
                viewer_key,
                profile,
                job_id,
                stage="local_extraction",
                progress=42,
                message="Using secure targeted extraction for this article.",
            )
            item = fetch_personal_article(url)

        item["category"] = assign_category(
            item.get("title", ""),
            item.get("full_contents") or item.get("summary", ""),
        )
        item["region"] = apply_learned_region(item, profile).get(
            "region", "Global"
        )
        item["extracted_by"] = extraction_engine
        item["private_scope"] = "current_viewer_only"
        item["origin"] = "personal_briefing"
        item["submitted_url"] = url
        item["id"] = f"personal-{job_id}"

        update_personal_briefing_job(
            viewer_key,
            profile,
            job_id,
            stage="summarizing",
            progress=68,
            message=(
                "Samsung Chat is shaping the summary and strategic context."
                if capabilities.get("chat")
                else "Local AI is shaping the summary and strategic context."
            ),
        )
        if capabilities.get("chat"):
            item = enrich_final_articles(
                [item],
                profile,
                use_chat=True,
            )[0]
        else:
            if enrich_article_image_metadata is not None:
                item = enrich_article_image_metadata(item)
            item = apply_local_bart_fallback([item], profile)[0]
        existing_insight = str(
            item.get("why_it_matters") or item.get("why_matters") or ""
        ).strip()
        if existing_insight:
            item["why_matters"] = existing_insight
            item["insight_source"] = item.get("summarized_by") or "stored"
        else:
            item["why_matters"], item["insight_source"] = generate_why_it_matters(
                item,
                profile,
            )
        item["why_it_matters"] = item["why_matters"]
        item["created_at"] = datetime.datetime.now().isoformat(
            timespec="seconds"
        )
        item = cluster_personal_briefing_article(
            viewer_key,
            profile,
            item,
        )

        update_personal_briefing_job(
            viewer_key,
            profile,
            job_id,
            status="complete",
            stage="complete",
            progress=100,
            message="Your private briefing is ready.",
            article=item,
            error=None,
        )
    except Exception as error:
        print(
            f"[PERSONAL:{profile}] {url} failed: "
            f"{type(error).__name__}: {error}",
            flush=True,
        )
        update_personal_briefing_job(
            viewer_key,
            profile,
            job_id,
            status="failed",
            stage="failed",
            progress=100,
            message="This article could not be prepared.",
            error=f"{type(error).__name__}: {error}"[:500],
        )


def resume_personal_briefing_jobs():
    store = PERSONAL_BRIEFING_STORE.read()
    for viewer_key, profiles in store.items():
        if not isinstance(profiles, dict):
            continue
        for profile, jobs in profiles.items():
            for job in jobs if isinstance(jobs, list) else []:
                if job.get("status") in {"queued", "processing"}:
                    update_personal_briefing_job(
                        viewer_key,
                        profile,
                        job.get("id"),
                        status="queued",
                        stage="queued",
                        progress=5,
                        message="Resumed after server restart.",
                    )
                    try:
                        personal_briefing_executor.submit(
                            process_personal_briefing_job,
                            viewer_key,
                            profile,
                            job.get("id"),
                            job.get("url"),
                        )
                    except Exception as error:
                        update_personal_briefing_job(
                            viewer_key,
                            profile,
                            job.get("id"),
                            status="failed",
                            stage="dispatch_failed",
                            progress=100,
                            message=(
                                "The private briefing worker could not restart. "
                                "Use Retry when the service is ready."
                            ),
                            error=f"{type(error).__name__}: {error}"[:500],
                        )
                        print(
                            f"[PERSONAL:{profile}] Could not resume job "
                            f"{job.get('id')}: {type(error).__name__}: {error}",
                            flush=True,
                        )


def save_training_vote(
    keywords,
    summary,
    vote,
    title="",
    profile=DEFAULT_PROFILE,
    *,
    consensus_article_id="",
    consensus_meta=None,
):
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    training_file = get_training_file_for_profile(profile)
    new_row = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "title": str(title or "").strip(),
        "keyword": keywords,
        "summary": str(summary or "").strip(),
        "label": vote,
        "profile": profile,
    }
    if consensus_article_id:
        new_row["origin"] = "reaction_consensus"
        new_row["consensus_article_id"] = str(consensus_article_id)[:128]
        new_row["consensus"] = dict(consensus_meta or {})
    with file_lock:
        memory = []
        if os.path.exists(training_file):
            try:
                with open(training_file, "r", encoding="utf-8") as f:
                    memory = json.load(f)
            except json.JSONDecodeError:
                memory = []

        # A mature aggregate is one authoritative row per article. If later
        # votes flip the consensus, replace the previous aggregate instead of
        # teaching the Bouncer contradictory labels for the same story.
        if consensus_article_id:
            memory = [
                row for row in memory
                if str(row.get("consensus_article_id") or "") != str(consensus_article_id)
            ]

        normalized_title = str(title or "").strip().lower()[:150]
        normalized_new = str(summary or "").strip().lower()[:200]
        normalized_vote = str(vote or "").strip().lower()
        is_duplicate = False
        for existing in memory:
            existing_title = existing.get("title", "").strip().lower()[:150]
            existing_summary = existing.get("summary", "").strip().lower()[:200]
            existing_vote = existing.get("label", "").strip().lower()
            if (
                existing_title == normalized_title
                and existing_summary == normalized_new
                and existing_vote == normalized_vote
            ):
                is_duplicate = True
                break

        if not is_duplicate:
            memory.append(new_row)
            temp_file = f"{training_file}.{secrets.token_hex(6)}.tmp"
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(memory, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_file, training_file)
        else:
            print(f"Dedup: Skipped duplicate {vote} vote for: {summary[:50]}...")

    return len(memory)


def reload_bouncer_model_for_profile(profile=DEFAULT_PROFILE):
    global bouncer_model
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    model_file = get_bouncer_model_file_for_profile(profile)
    if not os.path.exists(model_file):
        return False
    try:
        with open(model_file, "rb") as f:
            bouncer_models[profile] = pickle.load(f)
        if profile == DEFAULT_PROFILE:
            bouncer_model = bouncer_models.get(profile)
        return True
    except Exception as e:
        print(f"[BOUNCER:{profile}] Failed to reload model: {e}")
        return False


def _run_managed_child(command, *, cwd, key, timeout):
    """Track crawler, clustering and training children for safe shutdown."""
    with scheduler_process_lock:
        if scheduler_shutdown_event.is_set():
            raise RuntimeError("Shutdown requested before child process launch.")
        process = subprocess.Popen(command, cwd=cwd)
        scheduler_processes[key] = process
    try:
        return_code = process.wait(timeout=timeout)
        if return_code:
            raise subprocess.CalledProcessError(return_code, command)
    finally:
        try:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        finally:
            with scheduler_process_lock:
                if process.poll() is not None:
                    scheduler_processes.pop(key, None)


def retrain_and_reload(profile=DEFAULT_PROFILE):
    """Train one profile while serializing model replacement.

    The request-facing code calls :func:`enqueue_bouncer_retrain`; this
    function remains safe to call directly from a maintenance script as well.
    It deliberately waits for the lock instead of dropping a training event.
    """

    profile = profile if profile in PROFILE_CONFIGS else DEFAULT_PROFILE
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    if not pipeline_gate.begin_training(training_worker_stop):
        return False
    snapshot_path = None
    candidate_path = None
    try:
        if scheduler_shutdown_event.is_set() or scheduler_owner is None or not scheduler_owner.owned:
            return False
        training_path = Path(get_training_file_for_profile(profile))
        model_path = Path(get_bouncer_model_file_for_profile(profile))
        if not training_path.exists():
            return True
        token = secrets.token_hex(16)
        snapshot_path = training_path.with_name(f".{training_path.name}.{token}.tmp")
        candidate_path = model_path.with_name(f".{model_path.name}.{token}.candidate")
        with file_lock:
            data = training_path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        with snapshot_path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        TRAINING_APPLIED_STORE.update(lambda state: {
            **(state if isinstance(state, dict) else {}),
            profile: (state.get(profile) if isinstance(state, dict) else None) or "pending",
        })
        print(f"\n[BOUNCER:{profile}] Retraining with isolated data/model files...", flush=True)
        _run_managed_child(
            [sys.executable, "-m", "news_scrapper.train_bouncer", "--profile", profile,
             "--training-file", str(snapshot_path), "--model-file", str(candidate_path)],
            cwd=str(PROJECT_ROOT), key="training:" + profile,
            timeout=BOUNCER_TRAIN_TIMEOUT_SECONDS,
        )
        if scheduler_shutdown_event.is_set():
            return False
        with candidate_path.open("rb") as handle:
            candidate_model = pickle.load(handle)
        if not hasattr(candidate_model, "predict_proba") or set(candidate_model.classes_) != {0, 1}:
            raise RuntimeError("Candidate Gatekeeper does not have the expected binary classifier contract.")
        os.replace(candidate_path, model_path)
        global bouncer_model
        bouncer_models[profile] = candidate_model
        if profile == DEFAULT_PROFILE:
            bouncer_model = candidate_model
        TRAINING_APPLIED_STORE.update(lambda state: {
            **(state if isinstance(state, dict) else {}), profile: digest,
        })
        print(f"[BOUNCER:{profile}] Validated Gatekeeper promoted and reloaded.", flush=True)
        return True
    except Exception as e:
        print(f"[BOUNCER:{profile}] Failed to retrain Bouncer: {e}", flush=True)
        return False
    finally:
        try:
            for path in (snapshot_path, candidate_path,
                         candidate_path.with_suffix(candidate_path.suffix + ".tmp") if candidate_path else None):
                if path is not None:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError as error:
                        print(f"[BOUNCER] Could not remove staging file: {error}", flush=True)
        finally:
            pipeline_gate.release()


def _training_worker_loop():
    """Consume profile retraining requests until application shutdown."""

    while not training_worker_stop.is_set():
        try:
            profile = training_queue.get(timeout=0.5)
        except queue.Empty:
            continue
        if profile is None:
            training_queue.task_done()
            break

        with training_queue_lock:
            training_queued_profiles.discard(profile)
            training_running_profiles.add(profile)
        success = False
        try:
            success = retrain_and_reload(profile)
            if not success:
                # Feedback is already durable. Back off on a failed model
                # build instead of dropping it or spinning on the CPU.
                training_worker_stop.wait(600)
        finally:
            with training_queue_lock:
                training_running_profiles.discard(profile)
                # Votes that arrived while this profile was training are
                # represented by one follow-up run over the complete JSON file.
                if (not success or profile in training_dirty_profiles) and not training_worker_stop.is_set():
                    training_dirty_profiles.discard(profile)
                    training_queued_profiles.add(profile)
                    training_queue.put(profile)
            training_queue.task_done()


def _ensure_training_worker():
    global training_worker
    with training_queue_lock:
        if training_worker and training_worker.is_alive():
            return
        if training_worker_stop.is_set() or scheduler_shutdown_event.is_set():
            return
        training_worker = threading.Thread(
            target=_training_worker_loop,
            name="bouncer-training-worker",
            daemon=True,
        )
        training_worker.start()


def enqueue_bouncer_retrain(profile=DEFAULT_PROFILE):
    """Queue a profile retrain without losing rapid successive votes."""

    profile = profile if profile in PROFILE_CONFIGS else DEFAULT_PROFILE
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    if scheduler_owner is None or not scheduler_owner.owned or scheduler_shutdown_event.is_set():
        # The training JSON/reaction store is durable. Only the process
        # owning the runtime may replace the shared model.
        return {"status": "deferred", "profile": profile, "coalesced": True}
    _ensure_training_worker()
    with training_queue_lock:
        if training_worker_stop.is_set() or scheduler_shutdown_event.is_set():
            return {"status": "deferred", "profile": profile, "coalesced": True}
        if profile in training_running_profiles:
            training_dirty_profiles.add(profile)
            return {"status": "queued", "profile": profile, "coalesced": True}
        if profile in training_queued_profiles:
            return {"status": "queued", "profile": profile, "coalesced": True}
        training_queued_profiles.add(profile)
        training_queue.put(profile)
    return {"status": "queued", "profile": profile, "coalesced": False}


# ==========================================
# --- USAGE TRACKING HELPERS ---
# ==========================================
def load_tracker():
    if not os.path.exists(USAGE_TRACKER_FILE):
        return {}
    try:
        with open(USAGE_TRACKER_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}


def save_tracker(data):
    temp_file = f"{USAGE_TRACKER_FILE}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(temp_file, USAGE_TRACKER_FILE)


def get_device_id(ip, fingerprint):
    raw = f"{IP_HASH_SECRET}:{ip}:{fingerprint}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def get_viewer_key(ip):
    return hashlib.sha256(f"{IP_HASH_SECRET}:{ip}".encode("utf-8")).hexdigest()


def get_private_viewer_key(request: Request):
    """Use the authenticated Knox principal or the explicitly enabled legacy identity."""
    if knox_enabled():
        return bind_viewer_request(request)[0]
    return str(
        getattr(request.state, "private_viewer_key", "")
        or get_viewer_key(get_client_ip(request))
    )


def _private_item_identity(item):
    if not isinstance(item, dict):
        return str(item)
    return str(
        item.get("id")
        or item.get("article_key")
        or item.get("canonical_link")
        or item.get("link")
        or item.get("url")
        or item.get("title")
        or ""
    ).strip().casefold()


def _merge_private_buckets(current, legacy):
    """Merge legacy profile lists without duplicating saved items or jobs."""

    merged = dict(current) if isinstance(current, dict) else {}
    for profile, legacy_items in (legacy.items() if isinstance(legacy, dict) else []):
        destination = merged.setdefault(profile, [])
        if not isinstance(destination, list) or not isinstance(legacy_items, list):
            continue
        seen = {_private_item_identity(item) for item in destination}
        for item in legacy_items:
            identity = _private_item_identity(item)
            if identity and identity not in seen:
                destination.append(item)
                seen.add(identity)
    return merged


def claim_legacy_private_bucket(store: dict, request: Request):
    """Move an IP-keyed desk once to the first signed browser at that IP."""

    private_key = get_private_viewer_key(request)
    if knox_enabled():
        return private_key, False
    legacy_key = get_viewer_key(get_client_ip(request))
    if private_key == legacy_key:
        return private_key, False

    with viewer_identity_lock:
        claims = PRIVATE_VIEWER_CLAIMS.read()
        claims = claims if isinstance(claims, dict) else {}
        owner = claims.get(legacy_key)
        if owner is None:
            # Only a newly issued browser identity may reserve old data for
            # this IP. An existing identity that merely roamed onto a new IP
            # must never inherit that network's legacy private records.
            if not bool(getattr(request.state, "private_viewer_created", False)):
                return private_key, False
            claims[legacy_key] = private_key
            PRIVATE_VIEWER_CLAIMS.write(claims)
            owner = private_key

    if owner != private_key or legacy_key not in store:
        return private_key, False
    store[private_key] = _merge_private_buckets(
        store.get(private_key, {}),
        store.get(legacy_key, {}),
    )
    store.pop(legacy_key, None)
    return private_key, True


def migrate_tracker_privacy():
    """Replace legacy raw-IP analytics records with keyed hashes in place."""

    with tracker_lock:
        tracker = load_tracker()
        migrated = {}
        changed = False
        for old_device_id, device in tracker.items():
            record = dict(device or {})
            raw_ip = str(record.pop("ip", "") or "").strip()
            if raw_ip:
                record["ip_hash"] = get_viewer_key(raw_ip)
                record["owner"] = record.get("display_name") or get_team_owner_for_ip(raw_ip) or record.get("owner", "Unknown")
                record["known_team_member"] = bool(get_team_owner_for_ip(raw_ip))
                new_device_id = get_device_id(raw_ip, record.get("fingerprint", "unknown"))
                changed = True
            else:
                new_device_id = old_device_id
            migrated[new_device_id] = record
        if changed:
            save_tracker(migrated)
            print("[PRIVACY] Migrated legacy analytics records from raw IPs to keyed hashes.", flush=True)
        return changed


def load_viewer_profiles():
    if not os.path.exists(VIEWER_PROFILES_FILE):
        return {}
    try:
        with open(VIEWER_PROFILES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_viewer_profiles(data):
    temp_file = f"{VIEWER_PROFILES_FILE}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temp_file, VIEWER_PROFILES_FILE)


def get_signed_viewer_display_name(request: Request) -> str:
    """Display name for the signed browser viewer, never another browser's legacy row.

    Uses the signed principal profile; falls back to the IP legacy row only
    when no other signed principal has claimed it (claimed-elsewhere protection).
    Team-owner fallback is IP-derived and identical for browsers behind one NAT.
    """
    principal = get_private_viewer_key(request)
    if knox_enabled():
        return str(getattr(request.state, "knox_id", "") or "")
    ip = get_client_ip(request)
    profiles = load_viewer_profiles()
    legacy_key = get_viewer_key(ip)
    if principal in profiles and isinstance(profiles[principal], dict):
        return str(profiles[principal].get("display_name") or "")
    try:
        claims = PRIVATE_VIEWER_CLAIMS.read()
    except Exception:
        claims = {}
    owner = (claims or {}).get(legacy_key) if isinstance(claims, dict) else None
    if owner is not None and owner != principal:
        return ""
    claimed_elsewhere = any(
        key not in {principal, legacy_key}
        and profile.get("legacy_ip_principal") == legacy_key
        for key, profile in profiles.items()
    )
    viewer = profiles.get(principal) or ({} if claimed_elsewhere else profiles.get(legacy_key) or {})
    return str(viewer.get("display_name") or "")


def get_signed_migration_source(request: Request) -> dict:
    """Legacy IP profile visible to this signed browser, or {} if claimed elsewhere.

    Prevents a second browser behind one NAT from seeing another browser's
    claimed legacy display name in migration offers. Event/preference stores
    are never merged; this only gates the offer source.
    """
    if knox_enabled():
        return {}
    principal = get_private_viewer_key(request)
    ip = get_client_ip(request)
    legacy_key = get_viewer_key(ip)
    try:
        claims = PRIVATE_VIEWER_CLAIMS.read()
    except Exception:
        claims = {}
    owner = (claims or {}).get(legacy_key) if isinstance(claims, dict) else None
    if owner is not None and owner != principal:
        return {}
    profiles = load_viewer_profiles()
    source = profiles.get(legacy_key) or {}
    return source if isinstance(source, dict) else {}


def get_viewer_profile(ip):
    return load_viewer_profiles().get(get_viewer_key(ip), {})


def _article_identity(article):
    """Return a stable, profile-independent identity for a stored article."""

    if not isinstance(article, dict):
        return ""
    link = str(
        article.get("canonical_link")
        or article.get("link")
        or article.get("url")
        or ""
    ).strip().casefold()
    title = str(article.get("title") or "").strip().casefold()
    raw = link or title
    return hashlib.sha256(raw.encode("utf-8")).hexdigest() if raw else ""


def load_viewer_hidden_store():
    if not os.path.exists(VIEWER_HIDDEN_FILE):
        return {}
    try:
        with open(VIEWER_HIDDEN_FILE, "r", encoding="utf-8") as file_obj:
            data = json.load(file_obj)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_viewer_hidden_store(data):
    temp_file = f"{VIEWER_HIDDEN_FILE}.tmp"
    with open(temp_file, "w", encoding="utf-8") as file_obj:
        json.dump(data, file_obj, indent=2, ensure_ascii=False)
    os.replace(temp_file, VIEWER_HIDDEN_FILE)


def load_viewer_saved_store():
    data = JsonStore(Path(VIEWER_SAVED_FILE), dict).read()
    return data if isinstance(data, dict) else {}


def save_viewer_saved_store(data):
    return JsonStore(Path(VIEWER_SAVED_FILE), dict).write(data)


def get_viewer_saved_items(request, profile=None):
    profile_name = profile or get_profile_for_request(request)
    with viewer_saved_lock:
        store = load_viewer_saved_store()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        if migrated:
            save_viewer_saved_store(store)
        viewer_store = store.get(viewer_key, {})
        items = viewer_store.get(profile_name, [])
    return items if isinstance(items, list) else []


def get_viewer_hidden_items(request, profile=None):
    profile_name = profile or get_profile_for_request(request)
    with viewer_hidden_lock:
        store = load_viewer_hidden_store()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        if migrated:
            save_viewer_hidden_store(store)
        viewer_store = store.get(viewer_key, {})
        items = viewer_store.get(profile_name, [])
    return items if isinstance(items, list) else []


def filter_viewer_hidden(items, request, profile=None):
    hidden_keys = {
        str(item.get("article_key") or _article_identity(item))
        for item in get_viewer_hidden_items(request, profile)
    }
    return [
        item for item in (items or [])
        if _article_identity(item) not in hidden_keys
    ]


def record_browser_activity_best_effort(request, action, detail=None, *, event_id=None):
    """Analytics-only path; do not alter legacy tracking or recommendation state."""
    try:
        browser_key = getattr(request.state, "private_viewer_key", None)
        if not browser_key:
            return False
        return ACTIVITY_STORE.record(
            browser_key=browser_key, device_id="", action=action,
            profile=get_active_profile_name(request), detail=detail or {},
            event_id=event_id,
        )
    except Exception as error:
        print(f"[ANALYTICS] SQLite activity write failed: {type(error).__name__}", flush=True)
        return False


def record_usage_best_effort(ip, profile, fingerprint, action, detail="", *, browser_key=None, event_id=None):
    """Never turn a committed private desk action into an apparent failure."""

    try:
        return record_usage_activity(
            ip, profile, fingerprint, action, detail, browser_key=browser_key, event_id=event_id
        )
    except Exception as error:
        print(
            f"[USAGE] {action} tracking failed after the desk action committed: "
            f"{type(error).__name__}: {error}",
            flush=True,
        )
        return False


def record_recommendation_best_effort(
    request,
    response,
    action,
    detail,
    *,
    event_id="",
    occurred_at="",
    active_ms=0,
    visible_ratio=0.0,
):
    """Bridge a validated shared-surface action without breaking its UI task."""

    try:
        from news_scrapper.recommendation.router import record_shared_briefing_event

        return record_shared_briefing_event(
            request,
            response,
            track_action=action,
            detail=detail if isinstance(detail, dict) else {},
            event_id=event_id,
            occurred_at=occurred_at,
            active_ms=active_ms,
            visible_ratio=visible_ratio,
        )
    except Exception as error:
        print(
            f"[FOR YOU BRIDGE] Could not record {action}: "
            f"{type(error).__name__}: {error}",
            flush=True,
        )
        return {"accepted": 0, "duplicates": 0, "rejected": 1, "ignored": True}


def get_today():
    return datetime.datetime.now().strftime("%Y-%m-%d")


def get_empty_day():
    return {
        "page_loads": 0,
        "searches": [],
        "articles_clicked": 0,
        "votes_interested": 0,
        "votes_not_interested": 0,
        "saved_for_later": 0,
        "removed_from_saved": 0,
        "exports": [],
        "briefing_views": 0,
        "heartbeats": 0,
        "voc_feedback": [],
        "selections": 0,
        "approvals": 0,
        "personal_hides": 0,
        "workflow_removals": 0,
        "sources_added": 0,
        "action_counts": {},
        "events": [],
    }


def purge_old_entries(device_data, keep_days=30):
    cutoff = (
        datetime.datetime.now() - datetime.timedelta(days=keep_days)
    ).strftime("%Y-%m-%d")
    activity = device_data.get("activity", {})
    device_data["activity"] = {
        date: data for date, data in activity.items()
        if date >= cutoff
    }
    return device_data


# ==========================================
# Legacy default-only scheduler retained for archive compatibility; the
# profile-aware scheduler definition below is the runtime entry point.
# ==========================================
# Legacy interval implementation retired. One completion-based worker owns scans.
# ==========================================
# PROFILE-AWARE AUTONOMOUS SCHEDULER
# ==========================================
def run_scheduler_for_profile(profile: str, capabilities=None, stage_metrics=None):
    if UNIFIED_CORPUS_ENABLED and profile != UNIFIED_PROFILE:
        print(
            f"[SCHEDULER] Ignoring legacy '{profile}' partition; the unified "
            "catalog is scanned once per cycle.",
            flush=True,
        )
        return True
    if UNIFIED_CORPUS_ENABLED:
        profile = UNIFIED_PROFILE
    sweep_orphan_runtime_files(
        NEWS_RUNTIME_DIR,
        active_job_ids=set(active_jobs),
    )
    config = get_profile_config(profile)
    capabilities = capabilities or resolve_pipeline_capabilities()
    today = datetime.datetime.now()
    run_label = "unified" if UNIFIED_CORPUS_ENABLED else profile
    scheduler_job_id = f"scheduler_{run_label}_{today.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}"
    output_file = os.path.join(ROOT_DIR, f"ui_results_{scheduler_job_id}.json")
    cluster_file = os.path.join(ROOT_DIR, f"clustered_results_{scheduler_job_id}.json")
    history_dir = get_profile_history_dir(profile)

    timings = stage_metrics if stage_metrics is not None else {}

    def step(name, fn, *args, **kwargs):
        if scheduler_shutdown_event.is_set():
            raise RuntimeError("Shutdown requested before " + name)
        key = f"{profile}:{name}"
        with scheduler_lock:
            SCHEDULER_STATUS["stage"] = key
            SCHEDULER_STATUS["message"] = f"Processing {profile}: {name.replace('_', ' ')}"
        update_durable_scheduler_state(stage=key)
        started = time.monotonic()
        try:
            return fn(*args, **kwargs)
        finally:
            elapsed = round(time.monotonic() - started, 3)
            timings[key] = elapsed
            with scheduler_lock:
                SCHEDULER_STATUS["stage_timings"] = dict(timings)
            update_durable_scheduler_state(stage_timings=dict(timings))
            print(f"[SCHEDULER:{profile}] {name}: {elapsed:.2f}s", flush=True)

    if not os.path.exists(config["sites_file"]):
        print(f"[SCHEDULER:{profile}] Missing sites file: {config['sites_file']}")
        return False

    try:
        from_date = (today - datetime.timedelta(days=CRAWL_LOOKBACK_DAYS - 1)).strftime("%Y-%m-%d")
        to_date = today.strftime("%Y-%m-%d")
        cmd = [
            sys.executable, "-m", "scrapy", "crawl", "news_spider",
            "-a", f"keyword={config['keywords']}",
            "-a", f"from_date={from_date}",
            "-a", f"to_date={to_date}",
            "-a", "target_sites=All",
            "-a", f"sites_file={config['sites_file']}",
            "-a", f"discovery_only={'true' if capabilities['discovery_only'] else 'false'}",
            "-s", f"ROBOTSTXT_OBEY={'True' if SCRAPY_ROBOTSTXT_OBEY else 'False'}",
            "-s", "USER_AGENT=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "-s", "TWISTED_REACTOR=twisted.internet.asyncioreactor.AsyncioSelectorReactor",
            "-O", output_file,
        ]
        print(
            f"[SCHEDULER:{profile}] Starting scan: {scheduler_job_id} "
            f"(pipeline={capabilities['mode']}, "
            f"scrapy={'discovery-only' if capabilities['discovery_only'] else 'full extraction'})",
            flush=True,
        )
        if scheduler_shutdown_event.is_set():
            print(f"[SCHEDULER:{profile}] Shutdown requested; scan skipped.", flush=True)
            return False
        step("discovery", _run_managed_child, cmd, cwd=str(NEWS_CRAWLER_DIR),
             key="crawl:" + profile, timeout=3600)

        if not os.path.exists(output_file):
            raise RuntimeError("Scrapy completed without creating an output file")

        with open(output_file, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
        if not isinstance(raw_data, list):
            raise RuntimeError("Scrapy output must be a JSON list")

        web_search_used = bool(capabilities["web_search"])
        if web_search_used:
            print(
                f"[SCHEDULER:{profile}] Sending discovered URLs to Samsung "
                "Web Search before Gatekeeper scoring.",
                flush=True,
            )
            raw_data = step("web_extraction", enrich_raw_articles,
                raw_data, config["keywords"], profile,
                use_web_search=True, local_workers=SCHEDULER_IO_WORKERS,
            )

        if web_search_used:
            if config["use_bouncer"]:
                raw_data, dropped, low_priority = step("gatekeeper_enriched",
                    run_bouncer_filter_on_items, raw_data, profile, "scheduler_enriched"
                )
                print(
                    f"[SCHEDULER:{profile}] Dropped {dropped}; "
                    f"low priority kept {low_priority}.",
                    flush=True,
                )
        else:
            if config["use_bouncer"]:
                raw_data, dropped, low_priority = step("gatekeeper_raw",
                    run_bouncer_filter_on_items, raw_data, profile, "scheduler_raw"
                )
                print(
                    f"[SCHEDULER:{profile}] Dropped {dropped}; "
                    f"low priority kept {low_priority}.",
                    flush=True,
                )
            raw_data = step("local_extraction", enrich_raw_articles,
                raw_data, config["keywords"], profile,
                use_web_search=False, local_workers=SCHEDULER_IO_WORKERS,
            )
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(raw_data, f, indent=4, ensure_ascii=False)

        clustering_command = [
            sys.executable,
            "-m",
            "news_scrapper.semantic_clustering",
            "--job-id",
            scheduler_job_id,
        ]
        if capabilities["chat"]:
            clustering_command.append("--fast-mode")
            print(
                f"[SCHEDULER:{profile}] MiniLM clustering in fast mode; "
                "Samsung Chat owns final summarization.",
                flush=True,
            )
        else:
            clustering_command.append("--cache-local-summaries")
            print(
                f"[SCHEDULER:{profile}] MiniLM clustering with local BART "
                "summarization fallback and durable summary cache.",
                flush=True,
            )
        print(f"[SCHEDULER:{profile}] Fusion timeout: {SCHEDULER_CLUSTER_TIMEOUT_SECONDS}s", flush=True)
        step("semantic_clustering", _run_managed_child, clustering_command,
             cwd=str(PROJECT_ROOT), key="cluster:" + profile,
             timeout=SCHEDULER_CLUSTER_TIMEOUT_SECONDS)
        if not os.path.exists(cluster_file):
            print(f"[SCHEDULER:{profile}] Failed to generate cluster file.")
            return False
        with open(cluster_file, "r", encoding="utf-8") as f:
            results = json.load(f)
        if results and config["use_bouncer"]:
            results, dropped, low_priority = step("gatekeeper_final",
                run_bouncer_filter_on_items, results, profile, "scheduler_final"
            )
        for item in results:
            verticals = item.get("verticals") or []
            if isinstance(verticals, str):
                verticals = [verticals]
            vertical = str(item.get("vertical") or (verticals[0] if verticals else "")).strip().lower()
            legacy_profile = str(item.get("legacy_profile") or item.get("keyword_pack") or "").strip().lower()
            if vertical not in {"technology", "broadcast"}:
                vertical = "broadcast" if legacy_profile == BROADCAST_PROFILE else "technology"
            item["profile"] = "unified" if UNIFIED_CORPUS_ENABLED else profile
            item["legacy_profile"] = legacy_profile or (
                BROADCAST_PROFILE if vertical == "broadcast" else DEFAULT_PROFILE
            )
            item["vertical"] = vertical
            item["verticals"] = list(dict.fromkeys([*verticals, vertical]))
            item["audiences"] = item.get("audiences") or ["all"]
            item["category"] = assign_category(
                item.get("title", ""),
                item.get("master_summary", "") or item.get("snippet", ""),
            )
            item.update(apply_learned_region(item, profile))
        results = step("final_enrichment", enrich_final_articles,
            results, profile, use_chat=capabilities["chat"],
            local_workers=SCHEDULER_IO_WORKERS,
        )
        try:
            step("publication_quality_gate", validate_scheduler_publication, results)
        except BriefingPublicationRejected as rejection:
            # Outside history/pending: neither shadow import nor serving readers
            # can discover this diagnostic output as a published edition.
            rejected = (Path(INTELLIGENCE_STORE_DIR) / "rejected" / secrets.token_hex(8)
                        / f"briefing_{today.strftime('%Y-%m-%d_%H-%M-%S')}.json")
            atomic_publish(rejected, results)
            print(f"[SCHEDULER:{profile}] PUBLICATION REJECTED: {rejection}. "
                  f"Previous edition retained; diagnostic JSON: {rejected}", flush=True)
            return False
        step("archive_logging", learner.log_search_data, config["keywords"], results)
        edition = today.strftime("%Y-%m-%d_%H-%M-%S")
        history_path = os.path.join(history_dir, f"briefing_{edition}.json")
        with briefing_lock:
            if INTELLIGENCE_SQLITE_AUTHORITATIVE:
                # Unique pending directory avoids overwriting an earlier failed
                # publication. Only committed staging files are deleted.
                pending = Path(INTELLIGENCE_STORE_DIR) / "pending" / secrets.token_hex(8) / Path(history_path).name
                step("atomic_publication", atomic_publish, pending, results)
                cutoff_ns = int((time.time() - HISTORY_RETENTION_DAYS * 86400) * 10**9)
                step("sqlite_publication", INTELLIGENCE_DB.publish_file, pending, cutoff_ns=cutoff_ns)
                try:
                    pending.unlink()
                    pending.parent.rmdir()
                except OSError as cleanup_error:
                    print(f"[INTELLIGENCE DB] Committed; pending cleanup failed: {cleanup_error}", flush=True)
            else:
                step("atomic_publication", atomic_publish, history_path, results)
                _mirror_intelligence_file(history_path)
        purge_expired_history(profile)
        _reconcile_intelligence_shadow(prune=True)
        print(
            f"[SCHEDULER:{run_label}] Unified briefing complete: {history_path}",
            flush=True,
        )
        return True
    except subprocess.TimeoutExpired:
        print(f"[SCHEDULER:{profile}] Process timed out and was terminated.")
    except Exception as e:
        print(f"[SCHEDULER:{profile}] Critical failure: {e}")
    finally:
        cleanup_job_files(output_file, cluster_file)
    return False


SCHEDULER_RETRY_DELAY_SECONDS = max(
    30,
    int(os.environ.get("SCHEDULER_RETRY_DELAY_SECONDS", "600")),
)


def _set_scheduler_due_locked(due):
    global scheduler_due_at
    scheduler_due_at = due
    SCHEDULER_STATUS["next_run"] = timestamp(due)


def run_morning_briefing():
    """Admit one due run. Hold the model gate through durable publication."""
    global scheduler_manual_requested
    with scheduler_lock:
        if scheduler_shutdown_event.is_set() or SCHEDULER_STATUS["is_active"]:
            return
        if scheduler_owner is None or not scheduler_owner.owned:
            return
        if scheduler_due_at is None or scheduler_due_at > time.time():
            return
        manual_busy = any(job.get("status") in {"queued", "running"} for job in active_jobs.values())
        if manual_busy or not pipeline_gate.try_scan():
            stage = "waiting_for_manual_scan" if manual_busy else "waiting_for_gatekeeper_training"
            _set_scheduler_due_locked(time.time() + SCHEDULER_BUSY_RECHECK_SECONDS)
            SCHEDULER_STATUS.update(mode="deferred", stage=stage, message=stage.replace("_", " "))
            try:
                update_durable_scheduler_state(status="deferred", stage=stage,
                    next_due_at=timestamp(scheduler_due_at), retry_state="waiting")
            except Exception as error:
                print(f"[SCHEDULER] Could not persist deferred state: {error}", flush=True)
            return
        # The gate is now held. No training can start until the entire
        # scheduler cycle, including publication and diagnostics, finishes.
        scheduler_manual_requested = False
        _set_scheduler_due_locked(None)
        SCHEDULER_STATUS.update(
            is_active=True, mode="autonomous", message="Autonomous Engine Scanning...",
            stage="capability_preflight", stage_timings={}, last_error=None,
            last_started_at=timestamp(time.time()), run_queued=False,
        )
    run_id = f"cycle_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}"
    started = time.monotonic()
    print(f"[SCHEDULER] Cycle started: {format_scheduler_ist(time.time())}", flush=True)
    failed_profiles = []
    completed_profiles = []
    stage_metrics = {}
    serving_profiles = [UNIFIED_PROFILE] if UNIFIED_CORPUS_ENABLED else [DEFAULT_PROFILE, BROADCAST_PROFILE]
    try:
        update_durable_scheduler_state(
            run_id=run_id, scheduled_at=timestamp(time.time()), status="running",
            stage="capability_preflight", completed_partitions=[], failures=[],
            retry_state="none", publish_timestamp=None, next_due_at=None, stage_timings={},
        )
        ensure_profile_storage()
        preflight_started = time.monotonic()
        capabilities = resolve_pipeline_capabilities()
        stage_metrics["capability_preflight"] = round(time.monotonic() - preflight_started, 3)
        for profile in serving_profiles:
            if scheduler_shutdown_event.is_set():
                break
            update_durable_scheduler_state(active_partition=profile, completed_partitions=completed_profiles)
            if not run_scheduler_for_profile(profile, capabilities, stage_metrics):
                failed_profiles.append(profile)
            else:
                completed_profiles.append(profile)
        if not failed_profiles and not scheduler_shutdown_event.is_set() and len(completed_profiles) == len(serving_profiles):
            if not UNIFIED_CORPUS_ENABLED and UNIFIED_CORPUS_SHADOW_ENABLED:
                update_durable_scheduler_state(stage="publishing_unified_shadow")
                publish_unified_shadow(run_id)
            # Reactions are persisted immediately by their own APIs. Only
            # mature consensus becomes shared training data at this boundary.
            # Its queued trainer cannot acquire the gate until finalization.
            if not SCHEDULER_ONLY:
                try:
                    from news_scrapper.recommendation.router import process_reaction_consensus
                    consensus = process_reaction_consensus()
                    print(f"[FOR YOU] Reaction consensus batch: {consensus}", flush=True)
                except Exception as consensus_error:
                    print(f"[FOR YOU] Reaction consensus batch failed safely: {consensus_error}", flush=True)
    except Exception as error:
        failed_profiles = failed_profiles or ["orchestration"]
        print(f"[SCHEDULER] Orchestration failure: {error}", flush=True)
    finally:
        completed = time.time()
        stopped = scheduler_shutdown_event.is_set()
        failed = bool(failed_profiles) or len(completed_profiles) != len(serving_profiles)
        due = next_deadline(completed, enabled=SCHEDULER_ENABLED and not stopped,
            failed=failed, retry_seconds=SCHEDULER_RETRY_DELAY_SECONDS,
            interval_seconds=SCHEDULER_INTERVAL_SECONDS)
        status = "stopped" if stopped else "failed" if failed else "complete"
        elapsed = round(time.monotonic() - started, 3)
        try:
            update_durable_scheduler_state(
                status=status, stage=status, active_partition=None,
                completed_partitions=completed_profiles, failures=failed_profiles,
                retry_state="scheduled" if failed and due is not None else "none",
                completed_at=timestamp(completed), next_due_at=timestamp(due),
                stage_timings=stage_metrics, duration_seconds=elapsed,
            )
        except Exception as error:
            print(f"[SCHEDULER] Could not persist completion state: {error}", flush=True)
        finally:
            with scheduler_lock:
                _set_scheduler_due_locked(due)
                SCHEDULER_STATUS.update(
                    is_active=False, mode="idle", stage=status,
                    message="Scheduled scan stopped." if stopped else
                        "Scheduled scan failed; retry scheduled." if failed and due is not None else
                        "Scheduled scan failed." if failed else "Morning Briefing Complete.",
                    last_completed_at=timestamp(completed), last_profiles=serving_profiles,
                    last_failed_profiles=failed_profiles, stage_timings=dict(stage_metrics),
                    duration_seconds=elapsed, run_queued=False,
                    last_error="Failed: " + ", ".join(failed_profiles or ["incomplete cycle"])
                        if failed and not stopped else None,
                )
                pipeline_gate.release()
        print(
            f"[SCHEDULER] Cycle {status}: {format_scheduler_ist(completed)}; "
            f"duration: {elapsed:.1f}s; next run: {format_scheduler_ist(due)}",
            flush=True,
        )


def _scheduler_loop():
    """One worker waits for completion-based deadlines or an authorized Run Now."""
    while not scheduler_shutdown_event.is_set():
        with scheduler_lock:
            scheduler_wakeup.clear()
            if scheduler_shutdown_event.is_set():
                return
            due = scheduler_due_at
        if due is None:
            scheduler_wakeup.wait()
            continue
        remaining = due - time.time()
        if remaining > 0:
            scheduler_wakeup.wait(min(remaining, 60))
            continue
        try:
            run_morning_briefing()
        except Exception as error:
            print(f"[SCHEDULER] Worker error: {error}", flush=True)
            with scheduler_lock:
                if not SCHEDULER_STATUS["is_active"]:
                    _set_scheduler_due_locked(next_deadline(time.time(), enabled=SCHEDULER_ENABLED,
                        failed=True, retry_seconds=SCHEDULER_RETRY_DELAY_SECONDS))
            scheduler_wakeup.wait(1)


# ==========================================
# --- LIFECYCLE ---
# ==========================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler_owner, scheduler_worker, scheduler_manual_requested
    ensure_runtime_directories()
    sweep_orphan_runtime_files(NEWS_RUNTIME_DIR, active_job_ids=set(active_jobs))
    ensure_profile_storage()
    if not SCHEDULER_ONLY:
        migrate_tracker_privacy()
        if env_bool("TECHSCOUT_ACTIVITY_STORE_ENABLED", True):
            try:
                ACTIVITY_STORE.initialize()
                print("[ANALYTICS] SQLite activity store ready.", flush=True)
                with tracker_lock:
                    imported = ACTIVITY_STORE.migrate_legacy(USAGE_TRACKER_FILE)
                if imported:
                    print(f"[ANALYTICS] Imported {imported} legacy events (device identity only).", flush=True)
            except Exception as error:
                ACTIVITY_STORE.ready = False
                print(f"[ANALYTICS] SQLite initialization or migration failed: {type(error).__name__}", flush=True)
        try:
            imported_voc = VOC_STORE.initialize()
            print(f"[VOC] SQLite feedback store ready. Legacy records imported: {imported_voc}", flush=True)
        except Exception as error:
            print(f"[VOC] SQLite initialization failed: {type(error).__name__}", flush=True)
        resume_personal_briefing_jobs()
    scheduler_shutdown_event.clear()
    training_worker_stop.clear()
    scheduler_owner = SchedulerOwnership(NEWS_RUNTIME_DIR / "scheduler_owner.lock")
    owns_runtime = scheduler_owner.acquire()
    profiles = [UNIFIED_PROFILE] if UNIFIED_CORPUS_ENABLED else [DEFAULT_PROFILE, BROADCAST_PROFILE]
    if INTELLIGENCE_SQLITE_AUTHORITATIVE:
        try:
            health = INTELLIGENCE_DB.health()
            if not health["ok"]:
                raise RuntimeError(f"Intelligence database health check failed: {health}")
            print(f"[INTELLIGENCE DB] AUTHORITATIVE SQLite: {health['briefings']} briefings, "
                  f"{health['occurrences']} article occurrences, latest={health['latest']}", flush=True)
        except Exception:
            if owns_runtime:
                scheduler_owner.release()
            raise
    elif INTELLIGENCE_DB.is_authoritative():
        if owns_runtime:
            scheduler_owner.release()
        raise RuntimeError("Activated intelligence DB requires INTELLIGENCE_SQLITE_AUTHORITATIVE=true; refusing stale JSON rollback")
    adaptive_research_worker = None
    adaptive_research_stop = threading.Event()
    if owns_runtime:
        _reconcile_intelligence_shadow()
        saved_state = SCHEDULER_STATE_STORE.read()
        saved_state = saved_state if isinstance(saved_state, dict) else {}
        mtimes = []
        for profile in profiles:
            latest = get_latest_briefing_file_for_profile(profile)
            if latest:
                try:
                    mtimes.append(briefing_mtime(latest))
                except OSError:
                    pass
        with scheduler_lock:
            scheduler_manual_requested = False
            _set_scheduler_due_locked(startup_deadline(time.time(), saved_state,
                min(mtimes) if len(mtimes) == len(profiles) else None,
                enabled=SCHEDULER_ENABLED, interval_seconds=SCHEDULER_INTERVAL_SECONDS))
            SCHEDULER_STATUS.update(
                is_active=False, mode="idle", run_queued=False,
                scheduler_owner=True, automatic_enabled=SCHEDULER_ENABLED,
                last_completed_at=saved_state.get("completed_at"),
                stage_timings=saved_state.get("stage_timings") or {},
                duration_seconds=saved_state.get("duration_seconds"),
            )
        applied = TRAINING_APPLIED_STORE.read()
        applied = applied if isinstance(applied, dict) else {}
        for profile in profiles:
            if UNIFIED_MIGRATION_REPORT.get("model_needs_retrain") or needs_training(
                get_training_file_for_profile(profile), get_bouncer_model_file_for_profile(profile),
                applied.get(profile),
            ):
                enqueue_bouncer_retrain(profile)
        scheduler_worker = threading.Thread(target=_scheduler_loop, name="completion-scheduler", daemon=True)
        scheduler_worker.start()
        print(f"[SCHEDULER] Completion-based scheduler online; next run: {format_scheduler_ist(scheduler_due_at)}", flush=True)
        if not SCHEDULER_ONLY and env_bool("FOR_YOU_ENABLED", True) and env_bool("FOR_YOU_RANKING_V2_ENABLED", True) and env_bool("FOR_YOU_ADAPTIVE_ENABLED", False):
            from news_scrapper.recommendation.adaptive import research_refresh_loop
            adaptive_research_worker = threading.Thread(target=research_refresh_loop, args=(adaptive_research_stop,), name="adaptive-research-refresh", daemon=True)
            adaptive_research_worker.start()
            print("[FOR YOU] Independent research discovery refresh online.", flush=True)
    else:
        with scheduler_lock:
            _set_scheduler_due_locked(None)
            SCHEDULER_STATUS.update(scheduler_owner=False, automatic_enabled=False, mode="standby")
        print("[SCHEDULER] Runtime owned by another process; no scheduler or trainer started.", flush=True)
    try:
        yield
    finally:
        adaptive_research_stop.set()
        scheduler_shutdown_event.set()
        training_worker_stop.set()
        scheduler_wakeup.set()
        training_queue.put(None)
        with scheduler_process_lock:
            running_processes = list(scheduler_processes.values())
        for process in running_processes:
            try:
                if process.poll() is None:
                    process.terminate()
            except OSError:
                pass
        # Never surrender OS ownership while a cycle or training child may
        # still be using the runtime. A process exit releases the OS lock.
        if scheduler_worker is not None:
            scheduler_worker.join(timeout=5)
        if training_worker is not None:
            training_worker.join(timeout=5)
        if adaptive_research_worker is not None:
            adaptive_research_worker.join(timeout=5)
        if owns_runtime and not pipeline_gate.locked() and not (
            scheduler_worker and scheduler_worker.is_alive()
        ) and not (training_worker and training_worker.is_alive()) and not (adaptive_research_worker and adaptive_research_worker.is_alive()):
            with scheduler_process_lock:
                children_alive = any(p.poll() is None for p in scheduler_processes.values())
            if not children_alive:
                scheduler_owner.release()
        ml_executor.shutdown(wait=False)
        gatekeeper_executor.shutdown(wait=False)
        personal_briefing_executor.shutdown(wait=False)


# ==========================================
# ==========================================
# --- APP INIT ---
# ==========================================
app = FastAPI(lifespan=lifespan)
cors_allowed_origins = sorted(env_csv("NEWSSCRAPPER_CORS_ALLOWED_ORIGINS"))
if cors_allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Sense-Profile"],
    )


validate_identity_config()
_verified_knox_profiles = set()


def _register_knox_profile(request):
    principal = request.state.private_viewer_key
    if principal in _verified_knox_profiles:
        return
    employee = request.state.knox_id
    with tracker_lock:
        if principal in _verified_knox_profiles:
            return
        profiles = load_viewer_profiles()
        source = "verified_knox" if identity_mode() == "sampark_sso" else "knox_development"
        previous = profiles.get(principal) or {}
        if previous.get("knox_id") != employee or previous.get("identity_source") != source:
            profiles[principal] = {"knox_id": employee, "display_name": employee, "identity_source": source}
            save_viewer_profiles(profiles)
        if len(_verified_knox_profiles) >= 8192:
            _verified_knox_profiles.clear()
        _verified_knox_profiles.add(principal)


@app.middleware("http")
async def bind_private_viewer(request: Request, call_next):
    """Give the entire product one signed, browser-scoped viewer identity."""

    if SCHEDULER_ONLY:
        return JSONResponse({"detail": "Scheduler worker does not serve HTTP."}, status_code=503)
    identity = None
    if not request.url.path.startswith("/assets/"):
        request.state.private_viewer_cookie_middleware = True
        try:
            identity = bind_viewer_request(request)
        except HTTPException as error:
            return JSONResponse({"detail": error.detail}, status_code=error.status_code,
                                headers={"Cache-Control": "no-store"})
        if knox_enabled():
            # Enforce same-origin mutation policy at the application as well
            # as at the trusted Sampark gateway.
            if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-site mutation denied."}, status_code=403,
                                    headers={"Cache-Control": "no-store"})
            _register_knox_profile(request)
        if identity[1]:
            # Reserve any IP-keyed legacy desk for the first browser identity
            # created on that IP. The individual Saved/Briefing stores move
            # their bucket lazily when their endpoint is opened.
            claim_legacy_private_bucket({}, request)
    response = await call_next(request)
    if identity and identity[1]:
        set_viewer_cookie(request, response, identity[2])
    if identity and knox_enabled():
        response.headers['Cache-Control'] = 'private, no-store'
    return response

# ==========================================
# --- STATIC FILES ---
# ==========================================
abs_frontend_path = str(FRONTEND_DIST)
if os.path.exists(os.path.join(abs_frontend_path, "assets")):
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(abs_frontend_path, "assets")),
        name="assets",
    )


# ==========================================
# PROFILE ENDPOINT
# ==========================================
@app.get("/profile")
def get_profile(request: Request):
    profile = get_active_profile_name(request)
    config = get_profile_config(profile)
    response = {
        "status": "success",
        "ip": "" if knox_enabled() else get_client_ip(request),
        "profile": public_profile_name(profile),
        "label": config["label"],
        "is_broadcast": False if UNIFIED_CORPUS_ENABLED else profile == BROADCAST_PROFILE,
        "corpus": "unified" if UNIFIED_CORPUS_ENABLED else "partitioned",
    }
    # Local storage paths and cross-profile configuration are operational
    # diagnostics, not normal viewer data.
    if capability_service.has_capability(request, "system.status.detail"):
        response["paths"] = {
            "sites_file": config["sites_file"],
            "history_dir": config["history_dir"],
            "workflow_file": get_workflow_file_for_request(request),
            "not_interested_file": get_not_interested_file_for_profile(profile),
            "training_file": get_training_file_for_profile(profile),
            "bouncer_model_file": get_bouncer_model_file_for_profile(profile),
        }
        response["all_profiles"] = (
            {"unified": get_profile_debug_info(UNIFIED_PROFILE)}
            if UNIFIED_CORPUS_ENABLED
            else {
                DEFAULT_PROFILE: get_profile_debug_info(DEFAULT_PROFILE),
                BROADCAST_PROFILE: get_profile_debug_info(BROADCAST_PROFILE),
            }
        )
    return response


@app.get("/trends/access")
def get_profile_settings_access(request: Request):
    ip = get_client_ip(request)
    return {
        "allowed": False if knox_enabled() else ip in PROFILE_SETTINGS_ALLOWED_IPS,
        "ip": ip,
        "active_profile": get_active_profile_name(request),
        "owner": get_signed_viewer_display_name(request) if knox_enabled() else (get_viewer_profile(ip).get("display_name") or get_team_owner_for_ip(ip) or "Unknown"),
    }


# ==========================================
# --- EXPORT: POWERPOINT ---
# ==========================================
@app.post("/export-ppt")
async def export_ppt(http_request: Request, request: ExportRequest):
    REQUEST_LIMITER.check(
        "export", request_rate_identity(http_request), limit=20, window_seconds=60 * 60
    )
    if get_active_profile_name(http_request) == BROADCAST_PROFILE:
        raise HTTPException(
            status_code=403,
            detail="PowerPoint export is disabled for Broadcast profile.",
        )
    safe_filename = sanitize_filename(request.filename)
    template_path = PROJECT_ROOT / "template.pptx"
    if not template_path.exists():
        raise HTTPException(status_code=404, detail="template.pptx not found")

    prs = Presentation(template_path)
    cover_layout = None
    news_layout = None
    for layout in prs.slide_layouts:
        if layout.name == "CoverLayout":
            cover_layout = layout
        if layout.name == "NewsLayout":
            news_layout = layout

    if not cover_layout:
        cover_layout = prs.slide_layouts[0]
    if not news_layout:
        news_layout = prs.slide_layouts[0] if len(prs.slide_layouts) == 1 else prs.slide_layouts[1]

    ph_map = {"title": -1, "summary": -1, "link": -1, "insight": -1, "picture": -1, "date": -1, "team": -1}
    for shape in news_layout.placeholders:
        idx = shape.placeholder_format.idx
        if shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE:
            ph_map["picture"] = idx
            continue
        if shape.has_text_frame:
            text = shape.text.strip()
            if "#TITLE" in text: ph_map["title"] = idx
            elif "#SUMMARY" in text: ph_map["summary"] = idx
            elif "#LINK" in text: ph_map["link"] = idx
            elif "#INSIGHT" in text: ph_map["insight"] = idx
            elif "#DATE_HERE" in text: ph_map["date"] = idx
            elif "#Targated_SRID_Team" in text: ph_map["team"] = idx

    slide = prs.slides.add_slide(cover_layout)
    for shape in slide.shapes:
        if shape.has_text_frame and "#DATE_HERE" in shape.text:
            shape.text = datetime.datetime.now().strftime("%b'%y")

    for item in request.items:
        slide = prs.slides.add_slide(news_layout)
        ai_opinion = generate_opinion(item.master_summary)
        target_team = determine_target_team(item.title, item.master_summary)

        for shape in slide.placeholders:
            idx = shape.placeholder_format.idx
            if idx == ph_map["title"]:
                tf = shape.text_frame
                tf.clear()
                p = tf.paragraphs[0]
                kw = item.keywords_found[0] if item.keywords_found else ""
                if kw:
                    parts = re.split(f"({re.escape(kw)})", item.title, flags=re.IGNORECASE)
                    for part in parts:
                        run = p.add_run()
                        run.text = part
                        if part.lower() == kw.lower():
                            run.font.bold = True
                            run.font.underline = True
                            run.font.color.rgb = RGBColor(0, 112, 192)
                        else:
                            run.font.bold = True
                            run.font.color.rgb = RGBColor(0, 0, 0)
                else:
                    run = p.add_run()
                    run.text = item.title
                    run.font.bold = True
                    run.font.color.rgb = RGBColor(0, 0, 0)
            elif idx == ph_map["summary"]:
                tf = shape.text_frame
                tf.clear()
                target_summary = item.ppt_summary if item.ppt_summary else item.master_summary
                sentences = [s.strip() + "." for s in target_summary.split(". ") if s.strip()]
                if not sentences: sentences = [target_summary]
                for i, sentence in enumerate(sentences):
                    p = tf.add_paragraph() if i > 0 else tf.paragraphs[0]
                    p.text = f"• {sentence}"
                    p.font.name = "Calibri"
                    p.font.size = Pt(18)
            elif idx == ph_map["link"]:
                shape.text = item.link
                try: shape.text_frame.paragraphs[0].font.size = Pt(10)
                except: pass
            elif idx == ph_map["insight"]:
                shape.text = f"Insight : {ai_opinion}"
                try: shape.text_frame.paragraphs[0].font.size = Pt(14)
                except: pass
            elif idx == ph_map["date"]:
                shape.text = datetime.datetime.now().strftime("%b'%y")
            elif idx == ph_map["team"]:
                shape.text = f"Targeted SRID TEAM : {target_team}"
            elif idx == ph_map["picture"] or shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE:
                img_stream = download_image_for_export(item.top_image, add_border=False)
                if img_stream:
                    try:
                        left, top = shape.left, shape.top
                        width, height = shape.width, shape.height
                        pic = slide.shapes.add_picture(img_stream, left, top, width, height)
                        try: pic.click_action.hyperlink.address = item.link
                        except: pass
                    except Exception as e:
                        print(f"   [PPT] Insert Error: {e}")

    output = io.BytesIO()
    prs.save(output)
    output.seek(0)
    record_browser_activity_best_effort(http_request, "export_generated",
                                        {"format": "ppt", "item_count": len(request.items)})
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f"attachment; filename={safe_filename}"},
    )


# ==========================================
# --- EXPORT: EXCEL ---
# ==========================================
@app.post("/export-excel")
async def export_excel(http_request: Request, request: ExportRequest):
    REQUEST_LIMITER.check(
        "export", request_rate_identity(http_request), limit=20, window_seconds=60 * 60
    )
    safe_filename = sanitize_filename(request.filename)
    wb = Workbook()
    ws = wb.active
    ws.title = "SENSE Report"
    ws["A2"] = "Weekly Report"
    ws["A2"].font = Font(size=20, bold=True)

    headers = ["Sr. No.", "WK", "Date", "Name of the Initiator", "Category", "Keyword", "News Highlight", "URL"]
    header_fill = PatternFill(start_color="ADD8E6", end_color="ADD8E6", fill_type="solid")
    for col_num, header_title in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col_num, value=header_title)
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for idx, item in enumerate(request.items, 1):
        row_num = 4 + idx
        try:
            dt = datetime.datetime.strptime(item.date, "%Y-%m-%d")
            wk = dt.isocalendar()[1]
        except:
            wk = datetime.datetime.now().isocalendar()[1]

        initiator = getattr(item, "selected_by", "")
        category_val = getattr(item, "category", "Tech News")
        kw = ", ".join(item.keywords_found) if item.keywords_found else ""
        summary_sentences = [s.strip() + "." for s in item.master_summary.split(". ") if s.strip()]
        bullets = "\n".join([f"• {s}" for s in summary_sentences])
        highlight_text = f"{item.title.upper()}\n\n{bullets}"

        ws.cell(row=row_num, column=1, value=idx).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row_num, column=2, value=wk).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row_num, column=3, value=item.date).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row_num, column=4, value=initiator).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row_num, column=5, value=category_val.upper()).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row_num, column=6, value=kw).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row_num, column=7, value=highlight_text).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=row_num, column=8, value=item.link).alignment = Alignment(vertical="top")

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 6
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 22
    ws.column_dimensions["E"].width = 18
    ws.column_dimensions["F"].width = 20
    ws.column_dimensions["G"].width = 80
    ws.column_dimensions["H"].width = 40

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    record_browser_activity_best_effort(http_request, "export_generated",
                                        {"format": "excel", "item_count": len(request.items)})
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={safe_filename}"},
    )


# ==========================================
# --- EXPORT: WORD ---
# ==========================================
@app.post("/export-word")
async def export_word(http_request: Request, request: ExportRequest):
    REQUEST_LIMITER.check(
        "export", request_rate_identity(http_request), limit=20, window_seconds=60 * 60
    )
    safe_filename = sanitize_filename(request.filename)
    doc = Document()
    section = doc.sections[0]
    section.page_width = DocxInches(8.5)
    section.page_height = DocxInches(11)
    section.left_margin = DocxInches(1)
    section.right_margin = DocxInches(1)
    section.top_margin = DocxInches(1)
    section.bottom_margin = DocxInches(1)
    section.different_first_page_header_footer = True

    p_brand = doc.add_paragraph()
    run_brand = p_brand.add_run("Samsung General")
    run_brand.font.name = "Calibri"
    run_brand.font.size = DocxPt(7)
    run_brand.font.color.rgb = DocxRGBColor(0, 160, 70)
    p_brand.paragraph_format.space_before = DocxPt(0)
    p_brand.paragraph_format.space_after = DocxPt(0)

    header = section.header
    header_para = header.paragraphs[0]
    header_para.clear()
    run_h_left = header_para.add_run("SENSE Intelligence Brief")
    run_h_left.font.name = "Calibri"
    run_h_left.font.size = DocxPt(9)
    run_h_left.font.color.rgb = DocxRGBColor(120, 120, 120)
    header_para.add_run("\t")
    run_h_right = header_para.add_run(datetime.datetime.now().strftime("%d %B %Y"))
    run_h_right.font.name = "Calibri"
    run_h_right.font.size = DocxPt(9)
    run_h_right.font.color.rgb = DocxRGBColor(120, 120, 120)

    pPr_h = header_para._p.get_or_add_pPr()
    tabs_h = OxmlElement("w:tabs")
    tab_h = OxmlElement("w:tab")
    tab_h.set(qn("w:val"), "right")
    tab_h.set(qn("w:pos"), "9360")
    tabs_h.append(tab_h)
    pPr_h.append(tabs_h)
    pBdr_h = OxmlElement("w:pBdr")
    bottom_h = OxmlElement("w:bottom")
    bottom_h.set(qn("w:val"), "single")
    bottom_h.set(qn("w:sz"), "4")
    bottom_h.set(qn("w:space"), "1")
    bottom_h.set(qn("w:color"), "CCCCCC")
    pBdr_h.append(bottom_h)
    pPr_h.append(pBdr_h)

    footer = section.footer
    footer_para = footer.paragraphs[0]
    footer_para.clear()
    run_conf = footer_para.add_run("CONFIDENTIAL - For Internal Use Only")
    run_conf.font.name = "Calibri"
    run_conf.font.size = DocxPt(8)
    run_conf.font.color.rgb = DocxRGBColor(150, 150, 150)
    footer_para.add_run("\t")
    run_pg = footer_para.add_run()
    fldChar1 = OxmlElement("w:fldChar")
    fldChar1.set(qn("w:fldCharType"), "begin")
    instrText = OxmlElement("w:instrText")
    instrText.text = "PAGE"
    fldChar2 = OxmlElement("w:fldChar")
    fldChar2.set(qn("w:fldCharType"), "end")
    run_pg._r.append(fldChar1)
    run_pg._r.append(instrText)
    run_pg._r.append(fldChar2)
    run_pg.font.name = "Calibri"
    run_pg.font.size = DocxPt(8)
    run_pg.font.color.rgb = DocxRGBColor(150, 150, 150)

    pPr_f = footer_para._p.get_or_add_pPr()
    tabs_f = OxmlElement("w:tabs")
    tab_f = OxmlElement("w:tab")
    tab_f.set(qn("w:val"), "right")
    tab_f.set(qn("w:pos"), "9360")
    tabs_f.append(tab_f)
    pPr_f.append(tabs_f)
    pBdr_f = OxmlElement("w:pBdr")
    top_f = OxmlElement("w:top")
    top_f.set(qn("w:val"), "single")
    top_f.set(qn("w:sz"), "4")
    top_f.set(qn("w:space"), "1")
    top_f.set(qn("w:color"), "CCCCCC")
    pBdr_f.append(top_f)
    pPr_f.append(pBdr_f)

    def add_section_label(doc, text):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.name = "Calibri"
        run.font.size = DocxPt(11)
        run.font.bold = True
        run.font.color.rgb = DocxRGBColor(0, 51, 102)
        run.font.all_caps = True
        p.paragraph_format.space_before = DocxPt(12)
        p.paragraph_format.space_after = DocxPt(4)
        return p

    def add_rule(doc):
        p = doc.add_paragraph()
        pPr = p._p.get_or_add_pPr()
        pBdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "4")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "CCCCCC")
        pBdr.append(bottom)
        pPr.append(pBdr)
        p.paragraph_format.space_before = DocxPt(0)
        p.paragraph_format.space_after = DocxPt(10)

    for item in request.items:
        doc.add_page_break()
        p_title = doc.add_paragraph()
        p_title.paragraph_format.space_after = DocxPt(4)
        kw = item.keywords_found[0] if item.keywords_found else ""
        if kw:
            parts = re.split(f"({re.escape(kw)})", item.title, flags=re.IGNORECASE)
            for part in parts:
                run = p_title.add_run(part)
                run.font.name = "Calibri"
                run.font.size = DocxPt(16)
                run.font.bold = True
                run.font.color.rgb = DocxRGBColor(0, 0, 0)
        else:
            run = p_title.add_run(item.title)
            run.font.name = "Calibri"
            run.font.size = DocxPt(16)
            run.font.bold = True
            run.font.color.rgb = DocxRGBColor(0, 0, 0)

        region_text = (getattr(item, "region", None) or "Global").upper()
        importance = getattr(item, "importance_score", 0)
        p_meta = doc.add_paragraph()
        run_meta = p_meta.add_run(f"{item.date}     |     Region: {region_text}     |     Importance: {importance}/10")
        run_meta.font.name = "Calibri"
        run_meta.font.size = DocxPt(10)
        run_meta.font.color.rgb = DocxRGBColor(130, 130, 130)
        p_meta.paragraph_format.space_after = DocxPt(6)

        add_rule(doc)

        img_stream = download_image_for_export(item.top_image, add_border=True)
        if img_stream:
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(img_stream, width=DocxInches(5.5))
            p_img.paragraph_format.space_after = DocxPt(10)

        add_section_label(doc, "Intelligence Summary")
        sentences = [s.strip() + "." for s in item.master_summary.split(". ") if s.strip()]
        if not sentences: sentences = [item.master_summary]
        for sentence in sentences:
            p_b = doc.add_paragraph(style="List Bullet")
            run_b = p_b.add_run(sentence)
            run_b.font.name = "Calibri"
            run_b.font.size = DocxPt(11)
            run_b.font.color.rgb = DocxRGBColor(30, 30, 30)

        ai_opinion = generate_opinion(item.master_summary)
        add_section_label(doc, "Analysis")
        p_insight = doc.add_paragraph()
        p_insight.paragraph_format.left_indent = DocxInches(0.3)
        p_insight.paragraph_format.space_after = DocxPt(4)
        run_i = p_insight.add_run(ai_opinion)
        run_i.font.name = "Calibri"
        run_i.font.size = DocxPt(11)
        run_i.font.italic = True
        run_i.font.color.rgb = DocxRGBColor(80, 80, 80)

        team = determine_target_team(item.title, item.master_summary)
        add_section_label(doc, "Routing")
        p_team = doc.add_paragraph()
        run_team = p_team.add_run(team)
        run_team.font.name = "Calibri"
        run_team.font.size = DocxPt(11)
        run_team.font.color.rgb = DocxRGBColor(30, 30, 30)

        add_section_label(doc, "Sources")
        sources = item.sources if item.sources else []
        if sources:
            for source in sources:
                p_src = doc.add_paragraph()
                run_src = p_src.add_run(source.name)
                run_src.font.name = "Calibri"
                run_src.font.size = DocxPt(10)
                run_src.font.color.rgb = DocxRGBColor(60, 60, 60)
                p_src.paragraph_format.space_after = DocxPt(2)
        else:
            p_src = doc.add_paragraph()
            run_src = p_src.add_run(getattr(item, "source", "Unknown"))
            run_src.font.name = "Calibri"
            run_src.font.size = DocxPt(10)
            run_src.font.color.rgb = DocxRGBColor(60, 60, 60)

    output = io.BytesIO()
    doc.save(output)
    output.seek(0)
    record_browser_activity_best_effort(http_request, "export_generated",
                                        {"format": "word", "item_count": len(request.items)})
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={safe_filename}"},
    )


# ==========================================
# --- WORKFLOW ENDPOINTS ---
# ==========================================
@app.get("/workflow")
def get_workflow(request: Request):
    capabilities = capability_service.effective_capabilities(request)
    if not capabilities.intersection(
        {"review.news.view", "review.news.submit", "review.news.approve", "approved.view"}
    ):
        raise HTTPException(status_code=403, detail="You do not have access to the Review Center.")
    profile = get_profile_for_request(request)
    store = resolve_workflow_identities(load_workflow_store(request))
    return {
        "selected": (
            apply_learned_regions(store.get("selected", []), profile)
            if capabilities.intersection({"review.news.view", "review.news.submit", "review.news.approve"})
            else []
        ),
        "approved": (
            apply_learned_regions(store.get("approved", []), profile)
            if capabilities.intersection({"approved.view", "review.news.approve"})
            else []
        ),
        "profile": profile,
    }


@app.post("/workflow/select")
def select_news(request: Request, item: dict = Body(...)):
    capability_service.require_capability(request, "review.news.submit")
    profile = get_profile_for_request(request)
    viewer_key = get_private_viewer_key(request)
    viewer_name = get_signed_viewer_display_name(request).strip()
    submitted_name = str(item.get("selected_by") or "").strip()
    if not viewer_name and len(submitted_name) >= 2:
        viewer_name = submitted_name
    with workflow_lock:
        store = load_workflow_store(request)
        if any(i.get("title") == item.get("title") for i in store["selected"]):
            return {"status": "exists", "message": "Already selected", "profile": profile}
        item["profile"] = profile
        item["selected_by_id"] = viewer_key
        item["selected_by"] = viewer_name or "Unknown"
        store["selected"].append(item)
        save_workflow_store(store, request)
    record_browser_activity_best_effort(request, "workflow_select", {"title": item.get("title"), "article_key": _article_identity(item)})
    return {"status": "success", "count": len(store["selected"]), "profile": profile}


@app.post("/workflow/import")
def import_archived_news(request: Request, payload: dict = Body(...)):
    """Import selected archive signals into the shared profile review queue."""

    capability_service.require_capability(request, "review.news.submit")
    profile = get_profile_for_request(request)
    client_ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    viewer_name = get_signed_viewer_display_name(request).strip() or "Unknown"
    fingerprint = str(payload.get("_tracking_fingerprint") or "unknown")
    items = payload.get("items", [])
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="Select at least one archived signal.")
    if len(items) > 100:
        raise HTTPException(status_code=400, detail="Import no more than 100 signals at once.")

    imported = []
    existing = []
    now = datetime.datetime.now().isoformat(timespec="minutes")
    with workflow_lock:
        store = load_workflow_store(request)
        known = {
            _article_identity(item)
            for item in (store.get("selected", []) + store.get("approved", []))
        }
        for raw_item in items:
            if not isinstance(raw_item, dict):
                continue
            identity = _article_identity(raw_item)
            if not identity:
                continue
            if identity in known:
                existing.append(raw_item.get("title") or identity)
                continue
            item = dict(raw_item)
            item["profile"] = profile
            item["selected_by_id"] = viewer_key
            item["selected_by"] = viewer_name
            item["selected_at"] = now
            item["selection_source"] = "briefing_archive"
            store["selected"].append(item)
            imported.append(item)
            known.add(identity)
        if imported:
            save_workflow_store(store, request)

    if imported:
        representative = dict(imported[0])
        representative["item_count"] = len(imported)
        representative["screen"] = "briefing_archive"
        record_usage_activity(
            client_ip,
            profile,
            fingerprint,
            "archive_import",
            json.dumps(representative, ensure_ascii=False),
            browser_key=getattr(request.state, "private_viewer_key", None),
        )
        for item in imported[1:]:
            PERSONALIZATION_SERVICE.record_event(
                viewer_key,
                profile,
                "archive_import",
                item,
            )
    return {
        "status": "success",
        "imported": len(imported),
        "already_present": len(existing),
        "selected_count": len(store.get("selected", [])),
        "profile": profile,
    }


@app.post("/workflow/approve")
def approve_news(request: Request, payload: dict = Body(...)):
    capability_service.require_capability(request, "review.news.approve")
    profile = get_profile_for_request(request)
    item_title = payload.get("title")
    approver_key = get_private_viewer_key(request)
    approver_name = get_signed_viewer_display_name(request).strip() or "Authorized user"
    with workflow_lock:
        store = load_workflow_store(request)
        item_to_approve = next((i for i in store["selected"] if i["title"] == item_title), None)
        if not item_to_approve:
            return {"status": "error", "message": "Item not found", "profile": profile}
        store["selected"] = [i for i in store["selected"] if i["title"] != item_title]
        item_to_approve["profile"] = profile
        item_to_approve["approved_by_id"] = approver_key
        item_to_approve["approved_by"] = approver_name
        item_to_approve["approved_at"] = datetime.datetime.now().isoformat(timespec="minutes")
        store["approved"].append(item_to_approve)
        save_workflow_store(store, request)
    record_browser_activity_best_effort(request, "workflow_approve", {"title": item_title, "article_key": _article_identity(item_to_approve)})
    return {"status": "success", "message": "Approved", "profile": profile}


@app.post("/workflow/remove")
def remove_news(request: Request, payload: dict = Body(...)):
    profile = get_profile_for_request(request)
    title = payload.get("title")
    list_type = payload.get("list_type")
    if list_type not in ["selected", "approved"]:
        return {"status": "error", "message": "Invalid list type", "profile": profile}
    capability_service.require_capability(
        request,
        "review.news.approve" if list_type == "approved" else "review.news.submit",
    )
    with workflow_lock:
        store = load_workflow_store(request)
        before = len(store[list_type])
        store[list_type] = [i for i in store[list_type] if i["title"] != title]
        save_workflow_store(store, request)
        changed = len(store[list_type]) != before
    if changed:
        record_browser_activity_best_effort(request, "workflow_remove_" + list_type, {"title": title})
    return {"status": "success", "profile": profile}


# ==========================================
# --- REGION CORRECTION / LEARNING ENDPOINT ---
# ==========================================
@app.post("/region/correct")
def correct_region(request: Request, payload: dict = Body(...)):
    capability_service.require_capability(request, "region.correct")
    profile = get_active_profile_name(request)
    title = str(payload.get("title", "")).strip()
    region = normalize_region_label(payload.get("region"))
    keywords = normalize_region_keywords(payload.get("keywords", []))
    reason = str(payload.get("reason", "")).strip()
    if not title:
        raise HTTPException(status_code=400, detail="Article title is required")
    if not region:
        raise HTTPException(status_code=400, detail="Region must be Local or Global")
    if not keywords:
        raise HTTPException(
            status_code=400,
            detail="Add at least one keyword so future scans can learn this correction",
        )

    other_region = "Global" if region == "Local" else "Local"
    with region_learning_lock:
        learned = load_region_learning(profile)
        learned[other_region] = [
            keyword for keyword in learned[other_region] if keyword not in keywords
        ]
        for keyword in keywords:
            if keyword not in learned[region]:
                learned[region].append(keyword)
        learned["corrections"].append({
            "title": title,
            "previous_region": normalize_region_label(payload.get("previous_region")),
            "region": region,
            "keywords": keywords,
            "reason": reason,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        })
        learned["corrections"] = learned["corrections"][-500:]
        save_region_learning(learned, profile)

    return {
        "status": "success",
        "profile": profile,
        "region": region,
        "keywords": keywords,
        "message": f"Saved. Future scans will use {len(keywords)} learned keyword(s) for {region} signals.",
    }


# ==========================================
# --- SITES ENDPOINTS ---
# ==========================================
@app.get("/sites")
def get_sites(request: Request):
    capability_service.require_capability(request, "sources.view")
    profile = UNIFIED_PROFILE if UNIFIED_CORPUS_ENABLED else get_profile_for_request(request)
    sites_path = DEFAULT_SITES_FILE if UNIFIED_CORPUS_ENABLED else get_sites_file_for_profile(profile)
    if os.path.exists(sites_path):
        sites = load_sites(Path(sites_path))
        sites.sort(key=lambda x: x.get("name", "").lower())
        return sites
    return []


@app.post("/sites")
def add_site(site: dict, request: Request):
    capability_service.require_capability(request, "sources.manage")
    profile = UNIFIED_PROFILE if UNIFIED_CORPUS_ENABLED else get_profile_for_request(request)
    sites_path = DEFAULT_SITES_FILE if UNIFIED_CORPUS_ENABLED else get_sites_file_for_profile(profile)
    with sites_lock:
        sites = load_sites(Path(sites_path)) if os.path.exists(sites_path) else []
        requested_verticals = site.get("verticals") or site.get("vertical") or ["technology"]
        if isinstance(requested_verticals, str):
            requested_verticals = [requested_verticals]
        legacy_profile = (
            BROADCAST_PROFILE
            if "broadcast" in {str(value).strip().lower() for value in requested_verticals}
            else DEFAULT_PROFILE
        )
        normalized = normalize_site(
            {
                **site,
                "verticals": requested_verticals,
                "legacy_profile": site.get("legacy_profile") or legacy_profile,
                "audiences": site.get("audiences") or ["all"],
            },
            legacy_profile,
        )
        entrypoint = canonical_source_url(normalized.get("rss_url") or normalized.get("url"))
        if any(
            canonical_source_url(existing.get("rss_url") or existing.get("url")) == entrypoint
            for existing in sites
        ):
            raise HTTPException(status_code=409, detail="This source entrypoint already exists.")
        sites.append(normalized)
        temp_file = f"{sites_path}.{secrets.token_hex(6)}.tmp"
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(sites, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_file, sites_path)
    return {
        "status": "success",
        "profile": "unified" if UNIFIED_CORPUS_ENABLED else profile,
        "sites_file": sites_path,
        "source": normalized,
    }


def _write_unified_sites(sites_path: str, sites: list[dict]):
    temp_file = f"{sites_path}.{secrets.token_hex(6)}.tmp"
    try:
        with open(temp_file, "w", encoding="utf-8") as handle:
            json.dump(sites, handle, indent=4, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_file, sites_path)
    finally:
        if os.path.exists(temp_file):
            os.unlink(temp_file)


def _source_record_index(sites: list[dict], source_id: str) -> int | None:
    needle = str(source_id or "").strip().casefold()
    for index, source in enumerate(sites):
        aliases = {
            str(source.get("id") or "").strip().casefold(),
            canonical_source_url(source.get("rss_url") or source.get("url")).casefold(),
        }
        if needle in aliases:
            return index
    return None


@app.put("/sites/{source_id}")
def update_site(source_id: str, request: Request, payload: dict = Body(...)):
    """Update/toggle one record in the authoritative unified catalog."""

    capability_service.require_capability(request, "sources.manage")
    sites_path = DEFAULT_SITES_FILE if UNIFIED_CORPUS_ENABLED else get_sites_file_for_profile(
        get_profile_for_request(request)
    )
    with sites_lock:
        sites = load_sites(Path(sites_path)) if os.path.exists(sites_path) else []
        index = _source_record_index(sites, source_id)
        if index is None:
            raise HTTPException(status_code=404, detail="Source not found.")
        existing = sites[index]
        protected = {
            "id": existing.get("id"),
            "legacy_profile": existing.get("legacy_profile") or DEFAULT_PROFILE,
            "verticals": existing.get("verticals") or ["technology"],
            "audiences": existing.get("audiences") or ["all"],
        }
        updated = normalize_site({**existing, **payload, **protected}, protected["legacy_profile"])
        updated_entrypoint = canonical_source_url(updated.get("rss_url") or updated.get("url"))
        if any(
            position != index
            and canonical_source_url(source.get("rss_url") or source.get("url")) == updated_entrypoint
            for position, source in enumerate(sites)
        ):
            raise HTTPException(status_code=409, detail="This source entrypoint already exists.")
        sites[index] = updated
        _write_unified_sites(sites_path, sites)
    return {"status": "success", "profile": public_profile_name(UNIFIED_PROFILE), "source": updated}


@app.delete("/sites/{source_id}")
def delete_site(source_id: str, request: Request):
    """Remove one explicitly addressed source from the unified catalog."""

    capability_service.require_capability(request, "sources.manage")
    sites_path = DEFAULT_SITES_FILE if UNIFIED_CORPUS_ENABLED else get_sites_file_for_profile(
        get_profile_for_request(request)
    )
    with sites_lock:
        sites = load_sites(Path(sites_path)) if os.path.exists(sites_path) else []
        index = _source_record_index(sites, source_id)
        if index is None:
            raise HTTPException(status_code=404, detail="Source not found.")
        removed = sites.pop(index)
        _write_unified_sites(sites_path, sites)
    return {
        "status": "success",
        "profile": public_profile_name(UNIFIED_PROFILE),
        "removed": removed,
        "count": len(sites),
    }


# ==========================================
# --- STATUS ENDPOINT ---
# ==========================================
@app.get("/status")
def get_system_status(request: Request):
    active_profile = get_active_profile_name(request)
    details_allowed = capability_service.has_capability(request, "system.status.detail")
    cached_capabilities = pipeline_health_cache.get("result")
    with scheduler_lock:
        running_jobs = sum(
            1
            for job in active_jobs.values()
            if job.get("status") in {"queued", "running"}
        )
        response = {
            **SCHEDULER_STATUS,
            "scheduler_interval_seconds": SCHEDULER_INTERVAL_SECONDS,
            "io_workers": SCHEDULER_IO_WORKERS,
            "gatekeeper_training": {
                "queued": len(training_queued_profiles),
                "running_or_waiting": len(training_running_profiles),
                "dirty": len(training_dirty_profiles),
                "deferred_for_scan": bool(SCHEDULER_STATUS["is_active"] and (training_queued_profiles or training_running_profiles)),
            },
            "active_profile": public_profile_name(active_profile),
            "active_manual_jobs": running_jobs,
            "capacity_remaining": crawl_semaphore._value,
            "details_allowed": details_allowed,
            "pipeline": {
                "mode": (
                    cached_capabilities.get("mode", "awaiting_preflight")
                    if SAMSUNG_PIPELINE_ENABLED and cached_capabilities
                    else "samsung_preflight_pending"
                    if SAMSUNG_PIPELINE_ENABLED
                    else "local_models"
                ),
                "discovery_only": (
                    cached_capabilities.get("discovery_only", False)
                    if cached_capabilities
                    else False
                ),
                "web_search_enabled": WEB_SEARCH_ENRICHMENT_ENABLED,
                "chat_summary_enabled": FINAL_CHAT_SUMMARY_ENABLED,
                "automatic_local_fallback": True,
                "credentials_ready": SAMSUNG_PIPELINE_CREDENTIALS_READY,
            },
        }
        if details_allowed:
            response["pipeline"]["last_preflight"] = cached_capabilities
            response["profiles"] = (
                {"unified": get_profile_debug_info(UNIFIED_PROFILE)}
                if UNIFIED_CORPUS_ENABLED
                else {
                    DEFAULT_PROFILE: get_profile_debug_info(DEFAULT_PROFILE),
                    BROADCAST_PROFILE: get_profile_debug_info(BROADCAST_PROFILE),
                }
            )
        return response


@app.get("/scheduler/status")
def get_scheduler_status(request: Request):
    capability_service.require_capability(request, "scheduler.view")
    return get_system_status(request)


@app.post("/scheduler/run")
def trigger_scheduler_run(request: Request):
    global scheduler_manual_requested
    capability_service.require_capability(request, "scheduler.control")
    REQUEST_LIMITER.check(
        "scheduler.control", request_rate_identity(request), limit=3, window_seconds=60 * 60,
    )
    with scheduler_lock:
        if scheduler_owner is None or not scheduler_owner.owned or scheduler_shutdown_event.is_set():
            raise HTTPException(status_code=503, detail="This process does not own the scheduler.")
        if SCHEDULER_STATUS.get("is_active") or scheduler_manual_requested:
            raise HTTPException(status_code=409, detail="A scheduler run is already active or queued.")
        if any(job.get("status") in {"queued", "running"} for job in active_jobs.values()):
            raise HTTPException(status_code=409, detail="A manual scan is already running.")
        scheduler_manual_requested = True
        _set_scheduler_due_locked(time.time())
        SCHEDULER_STATUS.update(mode="queued", stage="queued", run_queued=True,
            message="Authorized scheduler run queued.")
        scheduler_wakeup.set()
    return {"status": "queued", "message": "A scheduler run was queued."}


# ==========================================
# DOSSIER INSIGHT ENDPOINT
# ==========================================
@app.post("/insight")
def get_dossier_insight(request: Request, item: dict = Body(...)):
    profile = get_active_profile_name(request)
    existing = str(
        item.get("why_it_matters")
        or item.get("why_matters")
        or ""
    ).strip()
    if existing:
        return {
            "status": "success",
            "profile": profile,
            "why_matters": existing,
            "generated_by": item.get("summarized_by") or "stored",
        }
    insight, generated_by = generate_why_it_matters(item, profile)
    return {
        "status": "success",
        "profile": profile,
        "why_matters": insight,
        "generated_by": generated_by,
    }


# ==========================================
# --- BRIEFING META ENDPOINT ---
# ==========================================
@app.get("/briefing/meta")
@_briefing_snapshot
def get_briefing_meta(request: Request):
    profile = get_profile_for_request(request)
    latest = get_latest_briefing_file_for_profile(profile)
    if not latest:
        return {"last_updated": None, "count": 0, "filename": None, "profile": public_profile_name(profile)}
    try:
        data = read_briefing_payload(latest)
        return {
            "last_updated": datetime.datetime.fromtimestamp(briefing_mtime(latest)).isoformat(),
            "filename": os.path.basename(latest),
            "count": len(general_news_items(data)),
            "profile": public_profile_name(profile),
        }
    except Exception:
        return {"last_updated": None, "count": 0, "filename": None, "profile": public_profile_name(profile)}


# ==========================================
# --- LATEST BRIEFING ENDPOINT ---
# ==========================================
@app.get("/latest-briefing")
@_briefing_snapshot
def get_latest_briefing(request: Request, include_hero: bool = False):
    profile = get_profile_for_request(request)
    client_ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    latest = get_latest_briefing_file_for_profile(profile)
    if latest:
        try:
            payload = read_briefing_payload(latest)
            data = general_news_items(payload)
            hero_extra = []
            if include_hero:
                from news_scrapper.samsung_internal_feed import all_news_hero_eligible
                hero_extra = [item for item in payload if is_regional_newsroom_only(item)
                              and all_news_hero_eligible(item)]
                hero_extra = filter_viewer_hidden(hero_extra, request, "default")
                hero_extra = filter_viewer_hidden(hero_extra, request, "broadcast")
                hero_extra = apply_learned_regions(hero_extra, profile)
            if data or hero_extra:
                visible_data = apply_learned_regions(
                    filter_viewer_hidden(data, request, profile),
                    profile,
                )
                ranked_data, personalization = PERSONALIZATION_SERVICE.rank_articles(
                    visible_data,
                    viewer_key,
                    profile,
                    get_viewer_saved_items(request, profile),
                )
                if include_hero:
                    ranked_data = [dict(item, all_news_hero_eligible=all_news_hero_eligible(item)) for item in ranked_data]
                signed_name = get_signed_viewer_display_name(request)
                personalization["viewer_name"] = (
                    signed_name
                    or get_team_owner_for_ip(client_ip)
                    or ""
                )
                return {
                    "status": "success",
                    "result": ranked_data,
                    **({"hero_extra": hero_extra} if include_hero else {}),
                    "type": "scheduler",
                    "source": "shared",
                    "profile": public_profile_name(profile),
                    "filename": os.path.basename(latest),
                    "generated_at": datetime.datetime.fromtimestamp(briefing_mtime(latest)).strftime("%d %b %Y, %I:%M %p"),
                    "personalization": personalization,
                }
        except Exception as e:
            return {"status": "error", "result": [], "profile": public_profile_name(profile), "message": str(e)}
    return {"status": "empty", "result": [], "profile": public_profile_name(profile)}


# ==========================================
# --- BRIEFING REMOVE/RESTORE (Disk) ---
# ==========================================
def _load_briefing_items(file_path: str) -> list:
    """Read one briefing as a list or fail before any paired state mutates."""

    try:
        items = read_briefing_payload(file_path)
    except (OSError, ValueError, TypeError) as error:
        raise RuntimeError(f"Could not read the shared briefing: {error}") from error
    if not isinstance(items, list):
        raise RuntimeError("The shared briefing has an invalid JSON shape.")
    return items


def _save_briefing_items(file_path: str, items: list):
    """Replace a briefing atomically so a failed write preserves the old file."""

    destination = os.path.abspath(file_path)
    if INTELLIGENCE_SQLITE_AUTHORITATIVE:
        if not BRIEFING_REPOSITORY.owns(destination):
            raise RuntimeError("Invalid SQLite briefing destination")
        INTELLIGENCE_DB.replace_briefing(Path(destination).name, items)
        return
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    temp_file = f"{destination}.{secrets.token_hex(6)}.tmp"
    try:
        with open(temp_file, "w", encoding="utf-8") as file_obj:
            json.dump(items, file_obj, indent=4, ensure_ascii=False)
            file_obj.flush()
            os.fsync(file_obj.fileno())
        os.replace(temp_file, destination)
        _mirror_intelligence_file(destination)
    finally:
        if os.path.exists(temp_file):
            try:
                os.unlink(temp_file)
            except OSError:
                pass


def _paired_state_failure(operation: str, error: Exception, rollback_error: Exception = None):
    """Raise a machine-readable failure for a paired briefing/store mutation."""

    if rollback_error is not None:
        raise HTTPException(
            status_code=500,
            detail={
                "status": "partial",
                "operation": operation,
                "state": "recovery_required",
                "recoverable": True,
                "message": (
                    f"The {operation} operation was interrupted and automatic rollback "
                    "also failed. Refresh the briefing and retry; an administrator can "
                    "reconcile the Not Interested store if needed."
                ),
                "cause": str(error),
                "rollback_error": str(rollback_error),
            },
        )
    raise HTTPException(
        status_code=503,
        detail={
            "status": "error",
            "operation": operation,
            "state": "rolled_back",
            "recoverable": True,
            "message": (
                f"The {operation} operation could not be completed. No paired state "
                "change was kept; retry safely."
            ),
            "cause": str(error),
        },
    )


@app.post("/briefing/remove")
def remove_from_briefing(request: Request, payload: dict = Body(...)):
    capability_service.require_capability(request, "gatekeeper.review")
    profile = get_profile_for_request(request)
    title = str(payload.get("title", "")).strip()
    if not title:
        raise HTTPException(status_code=400, detail="No title provided")

    try:
        with briefing_lock:
            latest = get_latest_briefing_file_for_profile(profile)
            if not latest:
                raise HTTPException(status_code=404, detail="No briefing file found")
            data = _load_briefing_items(latest)
            original_count = len(data)
            normalized_title = title.casefold()
            data = [
                item for item in data
                if str(item.get("title", "")).strip().casefold() != normalized_title
            ]
            removed = original_count - len(data)
            if removed > 0:
                _save_briefing_items(latest, data)
                print(f"[BRIEFING] Removed '{title[:50]}' from {os.path.basename(latest)}")
        return {"status": "success", "removed": removed, "remaining": len(data), "profile": profile}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Could not remove article from briefing: {e}") from e


@app.post("/briefing/restore")
def restore_to_briefing(request: Request, payload: dict = Body(...)):
    capability_service.require_capability(request, "gatekeeper.review")
    profile = get_profile_for_request(request)
    article = payload.get("article")
    if not isinstance(article, dict) or not str(article.get("title", "")).strip():
        raise HTTPException(status_code=400, detail="A titled article is required")

    try:
        with briefing_lock:
            latest = get_latest_briefing_file_for_profile(profile)
            if not latest:
                raise HTTPException(status_code=404, detail="No briefing file found")
            data = _load_briefing_items(latest)
            normalized_title = str(article.get("title", "")).strip().casefold()
            restored = not any(
                str(item.get("title", "")).strip().casefold() == normalized_title
                for item in data
            )
            if restored:
                data.insert(0, article)
                _save_briefing_items(latest, data)
                print(f"[BRIEFING] Restored '{article.get('title', '')[:50]}' to {os.path.basename(latest)}")
        return {"status": "success", "restored": restored, "count": len(data), "profile": profile}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Could not restore article to briefing: {e}") from e


# ==========================================
# --- READ-ONLY EXTRACTED INTELLIGENCE SEARCH ---
# ==========================================
def _archive_file_date(file_path: str):
    """Return the briefing date encoded in an extracted archive filename."""

    match = re.search(r"briefing_(\d{4}-\d{2}-\d{2})_", os.path.basename(file_path))
    if not match:
        return None
    try:
        return datetime.datetime.strptime(match.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def _article_archive_date(article: dict, fallback=None):
    """Read an article date without making any network or crawler request."""

    for key in ("date", "published_at", "publishedAt", "first_seen", "generated_at"):
        value = str(article.get(key) or "").strip()
        if not value:
            continue
        iso_candidate = value[:10]
        try:
            return datetime.datetime.strptime(iso_candidate, "%Y-%m-%d").date()
        except ValueError:
            continue
    return fallback


def _article_source_names(article: dict):
    names = []
    primary = str(article.get("source") or article.get("src") or "").strip()
    if primary:
        names.append(primary)
    for source in article.get("sources") or article.get("source_list") or []:
        if isinstance(source, dict):
            name = str(source.get("name") or source.get("title") or source.get("source") or "").strip()
        else:
            name = str(source).strip()
        if name:
            names.append(name)
    return list(dict.fromkeys(names))


@app.get("/internal-content/samsung-feed")
@_briefing_snapshot
def get_samsung_internal_feed(
    request: Request,
    limit: int = Query(100, ge=1, le=100),
    offset: int = Query(0, ge=0),
    channel: str | None = Query(None, pattern="^(global|local|sampark)$"),
    order: str = Query("ranked", pattern="^(ranked|newest)$"),
    focus: str | None = Query(None, max_length=2048),
    english_only: bool = False,
):
    """Page the complete retained Samsung archive; do not start a crawl.

    Legacy callers still receive at most 100 ranked entries per channel.
    New Samsung News callers can retrieve any later page with offset and order,
    without imposing a 100-article ceiling on the available corpus.
    Viewer-hidden items are filtered BEFORE page boundaries and counts.
    This route is exclusive to Samsung News and does not change All News.
    """
    from news_scrapper.samsung_internal_feed import build_samsung_internal_feed

    profile = get_profile_for_request(request)
    archive_files = [
        file_path
        for file_path in get_profile_history_files(profile)
        if os.path.basename(file_path).startswith("briefing_")
    ]
    # Preserve the original fast, capped response for existing callers.
    # Only Samsung News's opt-in paging/order/focus queries scan uncapped.
    if offset == 0 and channel is None and order == "ranked" and not focus:
        legacy = build_samsung_internal_feed(archive_files, limit=limit, read_payload=read_briefing_payload,
                                             english_only=english_only, signatures=briefing_signatures(archive_files) if INTELLIGENCE_SQLITE_AUTHORITATIVE else None)
        for channel_id in ("global", "local", "sampark"):
            visible = filter_viewer_hidden(legacy[channel_id], request, profile)
            legacy[channel_id] = apply_learned_regions(visible, profile)
            legacy["counts"][channel_id] = len(legacy[channel_id])
        legacy["profile"] = public_profile_name(profile)
        return legacy

    payload = build_samsung_internal_feed(archive_files, limit=None, read_payload=read_briefing_payload,
                                          english_only=english_only, signatures=briefing_signatures(archive_files) if INTELLIGENCE_SQLITE_AUTHORITATIVE else None)
    totals = {}
    focus_match = None
    focus_channel = None
    requested_focus = str(focus or "").strip()
    for channel_id in ("global", "local", "sampark"):
        visible = filter_viewer_hidden(payload[channel_id], request, profile)
        visible = apply_learned_regions(visible, profile)
        if order == "newest":
            # The projection is already ranked. Stable date sort makes each
            # subsequent offset page older, retaining quality order for ties.
            visible = sorted(
                visible,
                key=lambda item: str(
                    item.get("samsung_internal_date")
                    or item.get("published_at")
                    or item.get("date")
                    or item.get("first_seen")
                    or ""
                )[:10],
                reverse=True,
            )
        totals[channel_id] = len(visible)
        if requested_focus and focus_match is None:
            for item in visible:
                if requested_focus in {
                    str(item.get(key) or "") for key in (
                        "id", "canonical_link", "link", "url", "title", "samsung_original_title"
                    )
                }:
                    focus_match = item
                    focus_channel = channel_id
                    break
        paged = visible[offset:offset + limit] if channel in (None, channel_id) else []
        payload[channel_id] = paged
        payload["counts"][channel_id] = len(paged)
    payload["total_counts"] = totals
    payload["offset"] = offset
    payload["limit_per_channel"] = limit
    payload["order"] = order
    payload["focus_match"] = focus_match
    payload["focus_channel"] = focus_channel
    payload["profile"] = public_profile_name(profile)
    return payload


def _archive_search_terms(query: str):
    """Produce useful OR-search terms from natural text or comma-separated input."""

    raw = str(query or "").strip().casefold()
    if not raw:
        return []
    phrases = [part.strip() for part in raw.split(",") if part.strip()]
    words = re.findall(r"[\w.+#-]{2,}", raw, flags=re.UNICODE)
    return list(dict.fromkeys(phrases + words))


@_briefing_snapshot
def search_extracted_intelligence(
    profile: str,
    query: str,
    from_date: str = None,
    to_date: str = None,
    target_sites: str = None,
    limit: int = 250,
):
    """Search scheduler-produced JSON archives only.

    This function deliberately has no Scrapy, subprocess, HTTP, enrichment, or
    scheduler integration. It is the data boundary used by the UI's Scan
    screen so an interactive search can never launch an internet crawl.
    """

    terms = _archive_search_terms(query)
    if not terms:
        return {
            "status": "error",
            "message": "Enter at least one search term.",
            "results": [],
            "count": 0,
            "profile": profile,
            "search_scope": "extracted_archives_only",
            "crawler_started": False,
        }

    try:
        start = datetime.datetime.strptime(from_date, "%Y-%m-%d").date() if from_date else None
        end = datetime.datetime.strptime(to_date, "%Y-%m-%d").date() if to_date else None
    except ValueError:
        return {
            "status": "error",
            "message": "Dates must use YYYY-MM-DD format.",
            "results": [],
            "count": 0,
            "profile": profile,
            "search_scope": "extracted_archives_only",
            "crawler_started": False,
        }
    if start and end and start > end:
        start, end = end, start

    requested_sources = {
        source.strip().casefold()
        for source in str(target_sites or "").split(",")
        if source.strip() and source.strip().casefold() != "all"
    }

    archive_files = [
        file_path
        for file_path in get_profile_history_files(profile)
        if os.path.basename(file_path).startswith("briefing_")
    ]
    signatures = briefing_signatures(archive_files) if INTELLIGENCE_SQLITE_AUTHORITATIVE else {}
    archive_files.sort(key=lambda p: signatures[p][0] if p in signatures else os.path.getmtime(p), reverse=True)
    _archive_cache_invalidate_removed(set(archive_files))

    matches = {}
    scanned_articles = 0
    searchable_files = 0
    for file_path in archive_files:
        file_date = _archive_file_date(file_path)
        cached = _archive_cache_get(file_path, signatures.get(file_path))
        if cached is not None:
            payload, searchable_entries = cached
            searchable_files += 1
            # payload is already list of articles, searchable_entries is parallel list of precomputed searchable fields
            for idx, raw_article in enumerate(payload):
                if not isinstance(raw_article, dict):
                    continue
                scanned_articles += 1
                entry = searchable_entries[idx] if idx < len(searchable_entries) else None
                if entry is None:
                    continue
                article_date = _article_archive_date(raw_article, file_date)
                if start and (article_date is None or article_date < start):
                    continue
                if end and (article_date is None or article_date > end):
                    continue
                if requested_sources and not requested_sources.intersection(entry["normalized_sources"]):
                    continue
                matched_terms = [term for term in terms if term in entry["full_text"]]
                if not matched_terms:
                    continue
                score = 0
                whole_query = str(query or "").strip().casefold()
                if whole_query and whole_query in entry["title_text"]:
                    score += 18
                for term in matched_terms:
                    if term in entry["title_text"]:
                        score += 9
                    if term in entry["keyword_text"]:
                        score += 7
                    if term in entry["summary_text"]:
                        score += 3
                    else:
                        score += 1
                score += min(int(raw_article.get("source_count") or len(entry["source_names"]) or 1), 5)
                score += min(int(raw_article.get("importance_score") or 0) // 20, 5)
                article = apply_learned_region(dict(raw_article), profile)
                article["search_score"] = score
                article["matched_terms"] = matched_terms
                article["archive_file"] = os.path.basename(file_path)
                article["archive_date"] = article_date.isoformat() if article_date else None
                article["search_scope"] = "extracted_archives_only"
                stable_key = str(article.get("link") or article.get("url") or entry["title"] or "").strip().casefold()
                existing = matches.get(stable_key)
                if existing is None or score > existing.get("search_score", 0):
                    matches[stable_key] = article
            continue
        try:
            payload = read_briefing_payload(file_path)
        except (OSError, ValueError, TypeError):
            continue
        if not isinstance(payload, list):
            continue
        searchable_files += 1
        # Build searchable entries for caching
        searchable_entries = []
        for raw_article in payload:
            if not isinstance(raw_article, dict):
                searchable_entries.append(None)
                continue
            scanned_articles += 1
            article_date = _article_archive_date(raw_article, file_date)
            # We still need to apply filters; but for caching we store searchable strings unfiltered
            # Compute fields for cache
            source_names = _article_source_names(raw_article)
            normalized_sources = {name.casefold() for name in source_names}
            title = str(raw_article.get("title") or "")
            keywords = raw_article.get("keywords_found") or raw_article.get("keywords") or []
            if not isinstance(keywords, list):
                keywords = [keywords]
            summary = " ".join(
                str(raw_article.get(key) or "")
                for key in ("master_summary", "summary", "ppt_summary", "snippet")
            )
            full_text = " ".join(
                [
                    title,
                    summary,
                    str(raw_article.get("full_contents") or raw_article.get("full_content") or ""),
                    " ".join(str(value) for value in keywords),
                    " ".join(source_names),
                    str(raw_article.get("category") or ""),
                    str(raw_article.get("region") or ""),
                ]
            ).casefold()
            title_text = title.casefold()
            keyword_text = " ".join(str(value) for value in keywords).casefold()
            summary_text = summary.casefold()
            searchable_entries.append({
                "source_names": source_names,
                "normalized_sources": normalized_sources,
                "title": title,
                "title_text": title_text,
                "keyword_text": keyword_text,
                "summary_text": summary_text,
                "full_text": full_text,
            })
        # Store cache but preserve authoritative payload
        _archive_cache_set(file_path, payload, searchable_entries, signatures.get(file_path))
        # Now process this file's articles with filters (need to recount scanned_articles already incremented, so adjust logic)
        # Reset scanned_articles for this file to avoid double count? For first load we already counted, but we double counted above in cached path?
        # For non-cached path we counted inside searchable building; now we need to process matching again without double counting.
        # Instead, re-iterate for matching using same searchable_entries but without double counting scanned_articles (already counted)
        # To avoid complexity, we will process matching for this file after caching without incrementing scanned_articles again.
        for idx, raw_article in enumerate(payload):
            if not isinstance(raw_article, dict):
                continue
            entry = searchable_entries[idx] if idx < len(searchable_entries) else None
            if entry is None:
                continue
            article_date = _article_archive_date(raw_article, file_date)
            if start and (article_date is None or article_date < start):
                continue
            if end and (article_date is None or article_date > end):
                continue
            if requested_sources and not requested_sources.intersection(entry["normalized_sources"]):
                continue
            matched_terms = [term for term in terms if term in entry["full_text"]]
            if not matched_terms:
                continue
            score = 0
            whole_query = str(query or "").strip().casefold()
            if whole_query and whole_query in entry["title_text"]:
                score += 18
            for term in matched_terms:
                if term in entry["title_text"]:
                    score += 9
                if term in entry["keyword_text"]:
                    score += 7
                if term in entry["summary_text"]:
                    score += 3
                else:
                    score += 1
            score += min(int(raw_article.get("source_count") or len(entry["source_names"]) or 1), 5)
            score += min(int(raw_article.get("importance_score") or 0) // 20, 5)
            article = apply_learned_region(dict(raw_article), profile)
            article["search_score"] = score
            article["matched_terms"] = matched_terms
            article["archive_file"] = os.path.basename(file_path)
            article["archive_date"] = article_date.isoformat() if article_date else None
            article["search_scope"] = "extracted_archives_only"
            stable_key = str(article.get("link") or article.get("url") or entry["title"] or "").strip().casefold()
            existing = matches.get(stable_key)
            if existing is None or score > existing.get("search_score", 0):
                matches[stable_key] = article
        continue

    results = list(matches.values())
    results.sort(
        key=lambda article: (
            int(article.get("search_score") or 0),
            str(article.get("archive_date") or article.get("date") or ""),
            int(article.get("importance_score") or 0),
        ),
        reverse=True,
    )
    results = results[:limit] if limit is not None else results
    return {
        "status": "success",
        "results": results,
        "count": len(results),
        "profile": profile,
        "query": query,
        "from_date": start.isoformat() if start else None,
        "to_date": end.isoformat() if end else None,
        "archive_files_searched": searchable_files,
        "articles_searched": scanned_articles,
        "search_scope": "extracted_archives_only",
        "crawler_started": False,
    }


@app.get("/archive/search")
def search_archive(
    request: Request,
    query: str = Query(..., min_length=1),
    from_date: str = Query(None),
    to_date: str = Query(None),
    target_sites: str = Query(None),
    limit: int = Query(250, ge=1, le=500),
    offset: int = 0,
    sort: str = "relevance",
):
    profile = get_profile_for_request(request)
    result = search_extracted_intelligence(
        profile=profile,
        query=query,
        from_date=from_date,
        to_date=to_date,
        target_sites=target_sites,
        limit=None,
    )
    visible_results = filter_viewer_hidden(general_news_items(result.get("results", [])), request, profile)
    if sort == "date_desc":
        visible_results.sort(key=lambda article: (
            str(article.get("archive_date") or article.get("date") or ""),
            str(article.get("link") or article.get("title") or ""),
        ), reverse=True)
    offset = max(0, offset)
    result["total"] = len(visible_results)
    page = visible_results[offset:offset + limit]
    # Send the same display fields used by the shared news reader, not the
    # full raw bodies. Opening an already-returned result needs no extra lookup.
    from news_scrapper.archive_projection import project_archive_reader
    projected = [project_archive_reader(article) for article in page if isinstance(article, dict)]
    result["results"] = projected
    result["count"] = len(result["results"])
    result["has_more"] = offset + result["count"] < result["total"]
    # Authoritative search-history recording and low-strength intent signal
    try:
        from news_scrapper.recommendation.router import REPOSITORY
        from news_scrapper.recommendation.scoring import article_outcomes, article_topics, source_family
        viewer_key = get_private_viewer_key(request)
        state = REPOSITORY.read(viewer_key)
        remember = bool(state.get("preferences", {}).get("remember_search_history", True))
        if remember and offset == 0:
            # Record only the occurrence, never the query or filters.
            record_browser_activity_best_effort(request, "search_request")
        if remember and result["count"] > 0 and visible_results:
            # record history (deduplicated, bounded, length-limited)
            REPOSITORY.record_search_query(viewer_key, query)
            # only on first page (offset 0) to avoid duplicate per pagination
            if offset == 0:
                top = visible_results[:5]
                topics = []
                outcomes = []
                families = []
                for art in top:
                    try:
                        topics.extend(article_topics(art))
                    except Exception:
                        pass
                    try:
                        outcomes.extend(article_outcomes(art))
                    except Exception:
                        pass
                    try:
                        families.append(source_family(art))
                    except Exception:
                        pass
                # deduplicate and bound
                topics = list(dict.fromkeys(topics))[:4]
                outcomes = list(dict.fromkeys(outcomes))[:3]
                families = list(dict.fromkeys([f for f in families if f]))[:2]
                if topics or outcomes:
                    import hashlib, datetime
                    clean_q = " ".join(str(query).strip().split())[:120].casefold()
                    # Use repository's deduplication (60s) via append_events
                    event_id = hashlib.sha256(f"search_intent:{clean_q}:{viewer_key}".encode()).hexdigest()[:32]
                    # Use a fresh event_id with timestamp to allow deduplication window to handle rapid repeats
                    import time
                    event_id = hashlib.sha256(f"{clean_q}:{time.time() // 60:.0f}:{viewer_key}".encode()).hexdigest()[:32]
                    detail = {"query": clean_q, "topics": topics, "outcomes": outcomes, "source_family": families[0] if families else "tech_press", "source_families": families}
                    # Use an article_id from top result to satisfy served check exemption for search_intent (now exempted)
                    aid = ""
                    try:
                        from news_scrapper.recommendation.candidates import article_id as cand_id
                        aid = cand_id(top[0]) if top else clean_q
                    except Exception:
                        aid = clean_q
                    REPOSITORY.append_events(viewer_key, [{"event_id": event_id, "action": "search_intent", "article_id": aid, "occurred_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "detail": detail}])
    except Exception:
        pass
    return result


@app.post("/viewer/employee-directory/search")
def search_employee_directory(request: Request, response: Response, payload: dict = Body(...)):
    # The existing intranet portal is the trust boundary, not the browser
    # cookie (which is pseudonymous, not employee authentication).
    response.headers["Cache-Control"] = "no-store"
    if not TECHAXIS_DIRECTORY_ENABLED:
        raise HTTPException(status_code=503, detail="Colleague directory is not enabled.")
    if request.headers.get("sec-fetch-site") == "cross-site" or not getattr(request.state,"private_viewer_key",None):
        raise HTTPException(status_code=403, detail="Directory access unavailable.")
    query = payload.get("query")
    if not isinstance(query,str) or len(query)>100:
        raise HTTPException(status_code=400, detail="Invalid search.")
    # POST body keeps employee names out of ordinary URL/access logs.
    # No activity, recommendation, analytics or recipient tracking.
    REQUEST_LIMITER.check("employee_directory", request_rate_identity(request), limit=180, window_seconds=60)
    try:
        return {"items": EMPLOYEE_DIRECTORY.search(query)}
    except Exception:
        raise HTTPException(status_code=503, detail="Colleague directory is unavailable.")


@app.get("/archive/shared/{share_id}")
@_briefing_snapshot
def read_shared_article(request: Request, response: Response, share_id: str, workspace: str = Query("all-news")):
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") == "cross-site" or not getattr(request.state,"private_viewer_key",None):
        raise HTTPException(status_code=403, detail="Article access unavailable.")
    if not INTELLIGENCE_SQLITE_AUTHORITATIVE:
        raise HTTPException(status_code=503, detail="Shared articles require SQLite intelligence storage.")
    if not SHARE_ID.fullmatch(share_id) or workspace not in ("all-news","samsung-news"):
        raise HTTPException(status_code=404, detail="Article unavailable.")
    article = INTELLIGENCE_DB.resolve_share_id(share_id)
    destination = shared_workspace(article)
    if not destination:
        raise HTTPException(status_code=404, detail="This article is no longer available.")
    # Reapply current viewer policy; never disclose hidden or rejected content.
    visible = filter_viewer_hidden([article],request,"default")
    visible = filter_viewer_hidden(visible,request,"broadcast")
    if not visible or is_already_rejected(article.get("title",""), load_not_interested_store(request)):
        raise HTTPException(status_code=404, detail="This article is unavailable in your current news view.")
    if workspace != destination:
        return {"workspace":destination}
    from news_scrapper.archive_projection import project_archive_reader
    result = project_archive_reader(apply_learned_region(article,DEFAULT_PROFILE))
    return {"workspace":destination,"article":result}


@app.get("/archive/article")
def archive_article(
    request: Request,
    link: str = Query(None),
    url: str = Query(None),
    title: str = Query(None),
):
    """Bounded on-demand detail for one retained archive record.

    The list response stays projected; dossiers fetch the complete record here.
    Resolution reuses the engagement candidate pool, so viewer-hidden items and
    out-of-corpus forgeries resolve to 404 under the signed viewer scope.
    """
    detail = {}
    if link:
        detail["link"] = link
    if url:
        detail["url"] = url
    if title:
        detail["title"] = title
    if not detail:
        raise HTTPException(status_code=400, detail="Provide link, url, or title.")
    from news_scrapper.recommendation.router import _resolve_shared_article
    article = _resolve_shared_article(request, detail)
    if article is None or is_regional_newsroom_only(article):
        raise HTTPException(status_code=404, detail="This article is not available in general archive search.")
    return {"status": "success", "article": article}


# ==========================================
# --- HISTORY ENDPOINTS ---
# ==========================================
@app.get("/history/list")
@_briefing_snapshot
def get_history_list(request: Request, session_id: str = Query(None)):
    profile = get_active_profile_name(request)
    files = get_profile_history_files(profile)
    signatures = briefing_signatures(files) if INTELLIGENCE_SQLITE_AUTHORITATIVE else {}
    files.sort(key=lambda p: signatures[p][0] if p in signatures else os.path.getmtime(p), reverse=True)
    file_list = []
    for f in files:
        filename = os.path.basename(f)
        try:
            if filename.startswith("briefing_"):
                ts = filename.replace("briefing_", "").replace(".json", "")
                display_date = datetime.datetime.strptime(ts, "%Y-%m-%d_%H-%M-%S").strftime("%b %d, %Y - %I:%M %p")
                file_list.append({"filename": filename, "display": display_date, "type": "scheduler", "profile": profile})
            elif filename.startswith("manual_"):
                if not session_id: continue
                expected_prefix = f"manual_{session_id}_"
                if not filename.startswith(expected_prefix): continue
                ts = filename.replace(expected_prefix, "").replace(".json", "")
                display_date = datetime.datetime.strptime(ts, "%Y-%m-%d_%H-%M-%S").strftime("%b %d, %Y - %I:%M %p")
                file_list.append({"filename": filename, "display": display_date, "type": "manual", "profile": profile})
        except:
            pass
    return file_list


@app.get("/history/range")
@_briefing_snapshot
def get_history_by_range(request: Request, from_date: str, to_date: str, session_id: str = Query(None)):
    profile = get_active_profile_name(request)
    try:
        start_date = datetime.datetime.strptime(from_date, "%Y-%m-%d").date()
        end_date = datetime.datetime.strptime(to_date, "%Y-%m-%d").date()
    except ValueError:
        return {"status": "error", "message": "Invalid date format.", "profile": profile}

    merged_results = []
    seen_titles = set()
    files = get_profile_history_files(profile)
    for f in files:
        filename = os.path.basename(f)
        try:
            if filename.startswith("briefing_"):
                ts = filename.replace("briefing_", "").replace(".json", "")
                date_part = ts.split("_")[0]
            elif filename.startswith("manual_"):
                if not session_id: continue
                expected_prefix = f"manual_{session_id}_"
                if not filename.startswith(expected_prefix): continue
                ts = filename.replace(expected_prefix, "").replace(".json", "")
                date_part = ts.split("_")[0]
            else:
                continue

            file_date = datetime.datetime.strptime(date_part, "%Y-%m-%d").date()
            if start_date <= file_date <= end_date:
                data = read_briefing_payload(f)
                for item in general_news_items(data):
                    item = apply_learned_region(item, profile)
                    title = item.get("title", "")
                    if title not in seen_titles:
                        seen_titles.add(title)
                        merged_results.append(item)
        except:
            continue

    merged_results.sort(key=lambda x: x.get("date", ""), reverse=True)
    return {"status": "success", "count": len(merged_results), "results": merged_results, "profile": profile}


@app.get("/history/{filename}")
@_briefing_snapshot
def get_history_file(request: Request, filename: str):
    profile = get_active_profile_name(request)
    file_path = resolve_profile_history_file(filename, profile)
    if not file_path:
        raise HTTPException(status_code=404, detail="File not found")
    try:
        data = read_briefing_payload(file_path)
        return {"status": "success", "results": apply_learned_regions(general_news_items(data), profile), "profile": profile}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ==========================================
# VOC FEEDBACK STORE — SQLite
# ==========================================
from news_scrapper.voc_store import VocStore
from news_scrapper.voc_router import create_voc_router

VOC_FEEDBACK_FILE = os.path.join(ROOT_DIR, "voc_feedback.json")
VOC_STORE = VocStore(Path(ROOT_DIR) / "voc.db", VOC_FEEDBACK_FILE)


def _voc_principal(request: Request):
    # No legacy IP fallback for ownership of private tickets.
    return str(getattr(request.state, "private_viewer_key", "") or "")


def _voc_label(request: Request, principal: str):
    if knox_enabled():
        return get_signed_viewer_display_name(request), "verified_knox" if identity_mode() == "sampark_sso" else "knox_development"
    # Browser-scoped labels are not verified employee identities.
    try:
        record = capability_service.principal_record(principal)
        if record.get("display_name"):
            return str(record["display_name"]), "administrator_label"
        profile = load_viewer_profiles().get(principal) or {}
        if profile.get("display_name"):
            return str(profile["display_name"]), "self_reported"
    except Exception:
        pass
    return "", "browser"


def _voc_rate_limit(request: Request, principal: str):
    REQUEST_LIMITER.check("voc.submit", principal, limit=20, window_seconds=3600)
    if not knox_enabled():
        REQUEST_LIMITER.check("voc.submit.network", get_client_ip(request), limit=120, window_seconds=3600)


app.include_router(create_voc_router(
    VOC_STORE, principal=_voc_principal,
    require_review=lambda request: capability_service.require_capability(request, "voc.review"),
    label=_voc_label, audit=record_browser_activity_best_effort, rate_limit=_voc_rate_limit,
))


# ==========================================
# GATEKEEPER REVIEW
# ==========================================
GATEKEEPER_QUEUE_FILE = os.path.join(ROOT_DIR, "gatekeeper_restore_queue.json")


def require_gatekeeper_ip_access(request: Request):
    """Authorize destructive shared-feed actions by resolved client IP only."""
    ip = get_client_ip(request)
    if knox_enabled():
        return capability_service.require_capability(request, "gatekeeper.review")
    if ip not in GATEKEEPER_ALLOWED_IPS:
        capability_service.require_capability(request, "gatekeeper.review")
    return ip


def require_gatekeeper_access(request: Request):
    return require_gatekeeper_ip_access(request)


def load_dropped_articles():
    path = os.path.join(ROOT_DIR, "dropped_articles.json")
    try:
        with open(path, "r", encoding="utf-8") as file_obj:
            data = json.load(file_obj)
    except (OSError, ValueError):
        data = []
    output = []
    for index, raw in enumerate(data if isinstance(data, list) else []):
        item = dict(raw)
        if not item.get("id"):
            stable = f"{item.get('profile')}|{item.get('timestamp')}|{item.get('title')}|{index}"
            item["id"] = hashlib.sha256(stable.encode("utf-8")).hexdigest()[:24]
            item["legacy"] = True
        item.setdefault("status", "dropped")
        item.setdefault("updated_at", item.get("timestamp", ""))
        item.setdefault("keywords_found", item.get("keyword", []))
        item.setdefault("summary", item.get("master_summary", ""))
        item.setdefault("restore_eligible", bool(item.get("link")) and not item.get("legacy", False))
        output.append(item)
    return output


def save_dropped_articles(items):
    path = os.path.join(ROOT_DIR, "dropped_articles.json")
    temp = f"{path}.tmp"
    with open(temp, "w", encoding="utf-8") as file_obj:
        json.dump(items[-500:], file_obj, indent=2, ensure_ascii=False)
    os.replace(temp, path)


def load_gatekeeper_jobs():
    try:
        with open(GATEKEEPER_QUEUE_FILE, "r", encoding="utf-8") as file_obj:
            data = json.load(file_obj)
            return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_gatekeeper_jobs(jobs):
    temp = f"{GATEKEEPER_QUEUE_FILE}.tmp"
    with open(temp, "w", encoding="utf-8") as file_obj:
        json.dump(jobs[-200:], file_obj, indent=2, ensure_ascii=False)
    os.replace(temp, GATEKEEPER_QUEUE_FILE)


@app.get("/gatekeeper/access")
def gatekeeper_access(request: Request):
    ip = get_client_ip(request)
    profile = get_active_profile_name(request)
    return {
        "allowed": capability_service.has_capability(request, "gatekeeper.review"),
        "ip": ip,
        "owner": get_signed_viewer_display_name(request) if knox_enabled() else (get_viewer_profile(ip).get("display_name") or get_team_owner_for_ip(ip) or "Authorized user"),
        "active_profile": profile,
    }


@app.get("/gatekeeper/dropped")
def gatekeeper_dropped(
    request: Request,
    profile: str = Query("all"),
    status: str = Query("all"),
    search: str = Query(""),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
):
    require_gatekeeper_access(request)
    items = load_dropped_articles()
    if profile in PROFILE_CONFIGS:
        items = [item for item in items if item.get("profile", DEFAULT_PROFILE) == profile]
    scoped_items = list(items)
    counts = {"all": len(scoped_items)}
    for state in ("dropped", "queued", "processing", "restored", "failed"):
        counts[state] = sum(1 for item in scoped_items if item.get("status", "dropped") == state)
    counts["eligible"] = sum(1 for item in scoped_items if item.get("restore_eligible"))
    if status != "all":
        items = [item for item in items if item.get("status", "dropped") == status]
    query = search.strip().casefold()
    if query:
        items = [
            item for item in items
            if query in " ".join(
                str(item.get(key, ""))
                for key in ("title", "summary", "source", "keywords_found", "bouncer_reason")
            ).casefold()
        ]
    items.sort(key=lambda item: item.get("updated_at") or item.get("timestamp") or "", reverse=True)
    matched = len(items)
    page = items[offset : offset + limit]
    return {
        "status": "success",
        "items": page,
        "counts": counts,
        "total": len(scoped_items),
        "matched": matched,
        "count": len(page),
        "offset": offset,
        "limit": limit,
        "has_more": offset + len(page) < matched,
    }


@app.get("/gatekeeper/queue")
def gatekeeper_queue(request: Request, profile: str = Query("all")):
    require_gatekeeper_access(request)
    jobs = load_gatekeeper_jobs()
    if profile in PROFILE_CONFIGS:
        jobs = [job for job in jobs if job.get("profile") == profile]
    counts = {
        "queued": sum(1 for job in jobs if job.get("status") == "queued"),
        "processing": sum(1 for job in jobs if job.get("status") == "processing"),
        "completed": sum(1 for job in jobs if job.get("status") == "completed"),
        "failed": sum(1 for job in jobs if job.get("status") == "failed"),
    }
    return {
        "status": "success",
        "jobs": list(reversed(jobs[-50:])),
        "counts": counts,
        "worker": {"running": counts["processing"] > 0, "current_article": next((job.get("title") for job in jobs if job.get("status") == "processing"), None)},
    }


def update_gatekeeper_job(job_id: str, **changes):
    with gatekeeper_queue_lock:
        jobs = load_gatekeeper_jobs()
        job = next((entry for entry in jobs if entry.get("id") == job_id), None)
        if job:
            job.update(changes)
            save_gatekeeper_jobs(jobs)
        return job


def restore_gatekeeper_article(article_id: str, job_id: str):
    """Process one queued restore on the single background worker."""

    with dropped_lock:
        items = load_dropped_articles()
        item = next((entry for entry in items if entry.get("id") == article_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Dropped article not found.")
        if not item.get("restore_eligible"):
            raise HTTPException(status_code=409, detail="This legacy record lacks a restorable source URL.")
        profile = item.get("profile", DEFAULT_PROFILE)
        now = datetime.datetime.now().isoformat(timespec="seconds")
        item.update({"status": "processing", "updated_at": now, "restore_error": None})
        save_dropped_articles(items)
    update_gatekeeper_job(job_id, status="processing", updated_at=now)
    try:
        restored = enrich_raw_articles([item], get_profile_config(profile)["keywords"], profile)[0]
        restored = enrich_final_articles([restored], profile)[0]
        restored["profile"] = profile
        restored.pop("status", None)
        with briefing_lock:
            latest_file = get_latest_briefing_file_for_profile(profile)
            briefing = _load_briefing_items(latest_file) if latest_file else []
            identity = restored.get("link") or restored.get("title", "").casefold()
            if not any((entry.get("link") or entry.get("title", "").casefold()) == identity for entry in briefing):
                briefing.insert(0, restored)
            if not latest_file:
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                latest_file = os.path.join(get_profile_history_dir(profile), f"briefing_{timestamp}.json")
            _save_briefing_items(latest_file, briefing)
        with dropped_lock:
            items = load_dropped_articles()
            item = next(entry for entry in items if entry.get("id") == article_id)
            item.update({
                "status": "restored", "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "briefing_filename": os.path.basename(latest_file),
            })
            save_dropped_articles(items)
        update_gatekeeper_job(job_id, status="completed", updated_at=item["updated_at"], error=None)
        return item
    except Exception as error:
        with dropped_lock:
            items = load_dropped_articles()
            failed = next(entry for entry in items if entry.get("id") == article_id)
            failed.update({"status": "failed", "restore_error": str(error)[:500], "updated_at": datetime.datetime.now().isoformat(timespec="seconds")})
            save_dropped_articles(items)
        update_gatekeeper_job(job_id, status="failed", error=str(error)[:500], updated_at=failed["updated_at"])
        print(f"[GATEKEEPER:{profile}] Restore failed for {item.get('title', '')[:70]}: {error}", flush=True)


def queue_gatekeeper_article(article_id: str, retry: bool = False):
    with dropped_lock:
        items = load_dropped_articles()
        item = next((entry for entry in items if entry.get("id") == article_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Dropped article not found.")
        if not item.get("restore_eligible"):
            raise HTTPException(status_code=409, detail="This legacy record lacks a restorable source URL.")
        if item.get("status") in {"queued", "processing"}:
            return {"status": "exists", "item": item}
        if retry and item.get("status") != "failed":
            raise HTTPException(status_code=409, detail="Only failed restorations can be retried.")
        now = datetime.datetime.now().isoformat(timespec="seconds")
        item.update({"status": "queued", "updated_at": now, "restore_error": None})
        save_dropped_articles(items)

    job = {
        "id": secrets.token_hex(10),
        "article_id": article_id,
        "title": item.get("title", ""),
        "profile": item.get("profile", DEFAULT_PROFILE),
        "status": "queued",
        "attempts": 1,
        "created_at": now,
        "updated_at": now,
    }
    with gatekeeper_queue_lock:
        jobs = load_gatekeeper_jobs()
        job["attempts"] = 1 + sum(1 for entry in jobs if entry.get("article_id") == article_id)
        jobs.append(job)
        save_gatekeeper_jobs(jobs)
    gatekeeper_executor.submit(restore_gatekeeper_article, article_id, job["id"])
    return {"status": "queued", "item": item, "job": job}


@app.post("/gatekeeper/restore")
def gatekeeper_restore(request: Request, payload: dict = Body(...)):
    require_gatekeeper_access(request)
    article_id = str(payload.get("id", "")).strip()
    if not article_id:
        raise HTTPException(status_code=400, detail="Dropped article id is required.")
    return queue_gatekeeper_article(article_id)


@app.post("/gatekeeper/retry")
def gatekeeper_retry(request: Request, payload: dict = Body(...)):
    require_gatekeeper_access(request)
    article_id = str(payload.get("id", "")).strip()
    if not article_id:
        raise HTTPException(status_code=400, detail="Dropped article id is required.")
    return queue_gatekeeper_article(article_id, retry=True)


# ==========================================
# --- TRAINING ENDPOINTS ---
# ==========================================
@app.post("/train")
def save_training_data(request: Request, data: VotePayload, background_tasks: BackgroundTasks):
    capability_service.require_capability(request, "model.train")
    REQUEST_LIMITER.check(
        "model.train", request_rate_identity(request), limit=10, window_seconds=60 * 60
    )
    profile = get_active_profile_name(request)
    total = save_training_vote(data.keywords, data.summary, data.vote, data.title or "", profile)
    background_tasks.add_task(enqueue_bouncer_retrain, profile)
    return {"status": "success", "total_samples": total, "profile": profile, "retrain_scheduled": True}


# ==========================================
# --- NOT INTERESTED ENDPOINTS ---
# ==========================================
@app.post("/not-interested")
def add_not_interested(request: Request, background_tasks: BackgroundTasks, payload: dict = Body(...)):
    authorized_ip = require_gatekeeper_ip_access(request)
    profile = get_active_profile_name(request)
    title = str(payload.get("title", "")).strip()
    if not title:
        raise HTTPException(status_code=400, detail="An article title is required.")
    summary = (
        payload.get("master_summary")
        or payload.get("summary")
        or payload.get("snippet")
        or payload.get("full_content")
        or payload.get("full_contents")
        or ""
    )
    keywords = payload.get("keywords_found", [])
    entry = {
        "title": title,
        "master_summary": summary,
        "ppt_summary": payload.get("ppt_summary", ""),
        "snippet": payload.get("snippet", ""),
        "date": payload.get("date", ""),
        "link": payload.get("link", ""),
        "top_image": payload.get("top_image", ""),
        "sources": payload.get("sources", []),
        "importance_score": payload.get("importance_score", 0),
        "keywords_found": keywords,
        "region": payload.get("region", "Global"),
        "full_contents": payload.get("full_contents", ""),
        "category": payload.get("category", "Tech News"),
        "source": payload.get("source", "Unknown"),
        "sentiment": payload.get("sentiment", "neutral"),
        "is_fresh": payload.get("is_fresh", True),
        "first_seen": payload.get("first_seen", ""),
        "source_count": payload.get("source_count", 1),
        "entities": payload.get("entities", {}),
        "profile": profile,
        "rejected_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "rejected_by": get_signed_viewer_display_name(request) if knox_enabled() else payload.get("rejected_by", "authorized kill switch"),
        **({"rejected_by_id": authorized_ip} if knox_enabled() else {"rejected_by_ip": authorized_ip}),
    }
    store_before = []
    store_changed = False
    try:
        with not_interested_lock, briefing_lock:
            store_before = load_not_interested_store(request)
            already_rejected = is_already_rejected(title, store_before)
            latest = get_latest_briefing_file_for_profile(profile)
            briefing_before = _load_briefing_items(latest) if latest else []
            normalized_title = title.casefold()
            briefing_after = [
                item for item in briefing_before
                if str(item.get("title", "")).strip().casefold() != normalized_title
            ]
            store_after = list(store_before)
            if not already_rejected:
                store_after.append(entry)
                save_not_interested_store(store_after, request)
                store_changed = True
            try:
                if latest and len(briefing_after) != len(briefing_before):
                    _save_briefing_items(latest, briefing_after)
            except Exception as error:
                rollback_error = None
                if store_changed:
                    try:
                        save_not_interested_store(store_before, request)
                    except Exception as rollback:
                        rollback_error = rollback
                _paired_state_failure("reject", error, rollback_error)
    except HTTPException:
        raise
    except Exception as error:
        _paired_state_failure("reject", error)

    if already_rejected:
        return {
            "status": "exists",
            "message": "Already in Not Interested; shared briefing state reconciled.",
            "count": len(store_before),
            "briefing_removed": len(briefing_before) - len(briefing_after),
            "profile": profile,
        }

    try:
        save_training_vote(keywords, summary, "not_interested", title, profile)
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail={
                "status": "partial",
                "operation": "reject",
                "state": "content_committed_training_pending",
                "recoverable": True,
                "message": "The article was removed, but its learning vote could not be saved. Refresh before retrying.",
                "cause": str(error),
            },
        ) from error
    background_tasks.add_task(enqueue_bouncer_retrain, profile)

    return {
        "status": "success",
        "message": "Moved to Not Interested and removed from the shared briefing",
        "count": len(store_before) + 1,
        "briefing_removed": len(briefing_before) - len(briefing_after),
        "profile": profile,
        "retrain_scheduled": True,
    }


# ==========================================
# --- PERSONAL HIDDEN SIGNALS ---
# ==========================================
@app.get("/viewer/hidden")
def get_personal_hidden(request: Request):
    profile = get_profile_for_request(request)
    items = get_viewer_hidden_items(request, profile)
    return {
        "status": "success",
        "items": apply_learned_regions(items, profile),
        "count": len(items),
        "profile": profile,
        "scope": "current_viewer_only",
        "trains_bouncer": False,
    }


@app.post("/viewer/hidden")
def hide_for_current_viewer(request: Request, payload: dict = Body(...)):
    profile = get_profile_for_request(request)
    article_key = _article_identity(payload)
    if not article_key:
        raise HTTPException(status_code=400, detail="An article title or link is required.")

    changed = False
    with viewer_hidden_lock:
        store = load_viewer_hidden_store()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        if migrated:
            save_viewer_hidden_store(store)
        viewer_store = store.setdefault(viewer_key, {})
        items = viewer_store.setdefault(profile, [])
        if not any(
            str(item.get("article_key") or _article_identity(item)) == article_key
            for item in items
        ):
            entry = dict(payload)
            entry["article_key"] = article_key
            entry["hidden_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            entry["hidden_scope"] = "current_viewer_only"
            items.insert(0, entry)
            save_viewer_hidden_store(store)
            changed = True
    if changed:
        record_browser_activity_best_effort(request, "hide_personal",
                                            {"article_key": article_key, "title": payload.get("title")})

    return {
        "status": "success",
        "message": "Hidden from your feed only.",
        "count": len(items),
        "profile": profile,
        "scope": "current_viewer_only",
        "trains_bouncer": False,
    }


@app.post("/viewer/hidden/restore")
def restore_for_current_viewer(request: Request, payload: dict = Body(...)):
    profile = get_profile_for_request(request)
    target_key = str(payload.get("article_key") or _article_identity(payload))
    if not target_key:
        raise HTTPException(status_code=400, detail="An article title or link is required.")

    with viewer_hidden_lock:
        store = load_viewer_hidden_store()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        if migrated:
            save_viewer_hidden_store(store)
        viewer_store = store.setdefault(viewer_key, {})
        items = viewer_store.get(profile, [])
        remaining = [
            item for item in items
            if str(item.get("article_key") or _article_identity(item)) != target_key
        ]
        viewer_store[profile] = remaining
        save_viewer_hidden_store(store)
    if len(remaining) != len(items):
        record_browser_activity_best_effort(request, "restore_personal_hidden",
                                            {"article_key": target_key, "title": payload.get("title")})

    return {
        "status": "success",
        "message": "Signal restored to your feed.",
        "count": len(remaining),
        "profile": profile,
        "scope": "current_viewer_only",
        "trains_bouncer": False,
    }


# ==========================================
# --- PERSONAL URL BRIEFINGS ---
# ==========================================
@app.get("/viewer/briefings")
def get_personal_url_briefings(request: Request):
    profile = get_profile_for_request(request)
    with viewer_briefing_lock:
        store = PERSONAL_BRIEFING_STORE.read()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        if migrated:
            PERSONAL_BRIEFING_STORE.write(store)
        jobs = store.get(viewer_key, {}).get(profile, [])
    jobs = jobs if isinstance(jobs, list) else []
    return {
        "status": "success",
        "jobs": list(reversed(jobs)),
        "items": [
            job["article"]
            for job in reversed(jobs)
            if job.get("status") == "complete"
            and isinstance(job.get("article"), dict)
        ],
        "profile": profile,
        "scope": "current_viewer_only",
        "count": len(jobs),
        "active_count": sum(
            job.get("status") in {"queued", "processing"} for job in jobs
        ),
    }


@app.post("/viewer/briefings")
def create_personal_url_briefings(request: Request, payload: dict = Body(...)):
    profile = get_profile_for_request(request)
    client_ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    fingerprint = str(payload.get("_tracking_fingerprint") or "unknown")
    raw_value = payload.get("urls", [])
    if isinstance(raw_value, list):
        candidates = [str(value).strip() for value in raw_value]
    else:
        candidates = re.findall(r"https?://[^\s,]+", str(raw_value or ""))
    candidates = [value.rstrip(".,;") for value in candidates if value.strip()]
    if not candidates:
        raise HTTPException(
            status_code=400,
            detail="Paste at least one HTTP or HTTPS news article URL.",
        )
    if len(candidates) > PERSONAL_BRIEFING_MAX_URLS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Submit no more than {PERSONAL_BRIEFING_MAX_URLS} URLs "
                "at one time."
            ),
        )

    valid_urls, invalid = [], []
    for candidate in candidates:
        try:
            canonical = assert_public_article_url(candidate)
            if canonical not in valid_urls:
                valid_urls.append(canonical)
        except ValueError as error:
            invalid.append({"url": candidate, "error": str(error)})

    accepted, duplicates = [], []
    with viewer_briefing_lock:
        store = PERSONAL_BRIEFING_STORE.read()
        viewer_key, _ = claim_legacy_private_bucket(store, request)
        viewer = store.setdefault(viewer_key, {})
        jobs = viewer.setdefault(profile, [])
        existing_by_url = {
            str(job.get("url")): job
            for job in jobs
            if job.get("url")
        }
        now = datetime.datetime.now().isoformat(timespec="seconds")
        for url in valid_urls:
            existing = existing_by_url.get(url)
            if existing:
                duplicates.append(
                    {
                        "url": url,
                        "job_id": existing.get("id"),
                        "status": existing.get("status"),
                        "article_id": (
                            existing.get("article", {}).get("id")
                            if isinstance(existing.get("article"), dict)
                            else None
                        ),
                    }
                )
                continue
            job = {
                "id": secrets.token_hex(10),
                "url": url,
                "status": "queued",
                "stage": "queued",
                "progress": 5,
                "message": "Waiting for a private briefing worker.",
                "created_at": now,
                "updated_at": now,
                "profile": profile,
                "scope": "current_viewer_only",
                "article": None,
                "error": None,
            }
            jobs.append(job)
            existing_by_url[url] = job
            accepted.append(job)
        PERSONAL_BRIEFING_STORE.write(store)

    dispatch_failures = []
    for job in accepted:
        try:
            personal_briefing_executor.submit(
                process_personal_briefing_job,
                viewer_key,
                profile,
                job["id"],
                job["url"],
            )
        except Exception as error:
            failure = {
                "status": "failed",
                "stage": "dispatch_failed",
                "progress": 100,
                "message": (
                    "The private briefing worker could not start. "
                    "Use Retry when the service is ready."
                ),
                "error": f"{type(error).__name__}: {error}"[:500],
            }
            update_personal_briefing_job(
                viewer_key,
                profile,
                job["id"],
                **failure,
            )
            # Keep the response consistent with the committed job record so
            # the UI never claims work started when dispatch actually failed.
            job.update(failure)
            dispatch_failures.append(
                {
                    "job_id": job["id"],
                    "url": job["url"],
                    "error": failure["error"],
                    "retryable": True,
                }
            )
            print(
                f"[PERSONAL:{profile}] Could not dispatch job {job['id']}: "
                f"{failure['error']}",
                flush=True,
            )
    activity_tracked = record_usage_best_effort(
        client_ip,
        profile,
        fingerprint,
        "personal_briefing_submit",
        json.dumps(
            {
                "accepted": len(accepted),
                "duplicates": len(duplicates),
                "invalid": len(invalid),
            }
        ),
        browser_key=getattr(request.state, "private_viewer_key", None),
    )
    return {
        "status": "partial" if dispatch_failures else "accepted",
        "accepted": accepted,
        "duplicates": duplicates,
        "invalid": invalid,
        "dispatch_failures": dispatch_failures,
        "activity_tracked": activity_tracked,
        "profile": profile,
        "scope": "current_viewer_only",
    }


@app.post("/viewer/briefings/{job_id}/retry")
def retry_personal_url_briefing(
    job_id: str,
    request: Request,
):
    profile = get_profile_for_request(request)
    viewer_key = get_private_viewer_key(request)
    transition = {"job": None, "queued": False}

    def updater(store):
        nonlocal viewer_key
        viewer_key, _ = claim_legacy_private_bucket(store, request)
        jobs = store.setdefault(viewer_key, {}).setdefault(profile, [])
        job = next(
            (candidate for candidate in jobs if candidate.get("id") == job_id),
            None,
        )
        if not job:
            return store
        transition["job"] = dict(job)
        if job.get("status") in {"queued", "processing"}:
            return store
        job.update(
            {
                "status": "queued",
                "stage": "queued",
                "progress": 5,
                "message": "Retry queued.",
                "error": None,
                "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
        )
        transition["job"] = dict(job)
        transition["queued"] = True
        return store

    # The read/check/update is one critical section. Two simultaneous Retry
    # clicks can no longer submit the same URL to the worker twice.
    with viewer_briefing_lock:
        PERSONAL_BRIEFING_STORE.update(updater)

    job = transition["job"]
    if not job:
        raise HTTPException(status_code=404, detail="Private briefing job not found.")
    if not transition["queued"]:
        return {"status": "already_running", "job": job}
    try:
        personal_briefing_executor.submit(
            process_personal_briefing_job,
            viewer_key,
            profile,
            job_id,
            job.get("url"),
        )
    except Exception as error:
        failure_message = (
            "The private briefing worker could not start. "
            "Use Retry when the service is ready."
        )
        update_personal_briefing_job(
            viewer_key,
            profile,
            job_id,
            status="failed",
            stage="dispatch_failed",
            progress=100,
            message=failure_message,
            error=f"{type(error).__name__}: {error}"[:500],
        )
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "operation": "personal_briefing_retry",
                "state": "dispatch_failed",
                "recoverable": True,
                "message": failure_message,
                "job_id": job_id,
            },
        ) from error
    return {"status": "queued", "job_id": job_id}


@app.post("/viewer/briefings/clear")
def clear_personal_url_briefings(request: Request, payload: dict = Body(default={})):
    """Clear finished private URL jobs without interrupting active work."""

    profile = get_profile_for_request(request)
    client_ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    fingerprint = str(payload.get("_tracking_fingerprint") or "unknown")
    requested_scope = str(payload.get("scope") or "finished").strip().lower()
    if requested_scope not in {"finished", "failed", "complete"}:
        raise HTTPException(
            status_code=400,
            detail="Clear scope must be finished, failed, or complete.",
        )
    statuses = {
        "finished": {"complete", "failed"},
        "failed": {"failed"},
        "complete": {"complete"},
    }[requested_scope]
    removed = 0
    remaining = 0

    with viewer_briefing_lock:
        def updater(store):
            nonlocal removed, remaining, viewer_key
            viewer_key, _ = claim_legacy_private_bucket(store, request)
            viewer = store.setdefault(viewer_key, {})
            jobs = viewer.get(profile, [])
            jobs = jobs if isinstance(jobs, list) else []
            kept = [job for job in jobs if job.get("status") not in statuses]
            removed = len(jobs) - len(kept)
            remaining = len(kept)
            viewer[profile] = kept
            return store

        PERSONAL_BRIEFING_STORE.update(updater)

    activity_tracked = False
    if removed:
        activity_tracked = record_usage_best_effort(
            client_ip,
            profile,
            fingerprint,
            "personal_briefing_clear",
            json.dumps(
                {"removed": removed, "scope": requested_scope, "screen": "my_briefing"}
            ),
            browser_key=getattr(request.state, "private_viewer_key", None),
        )
    return {
        "status": "success",
        "removed": removed,
        "remaining": remaining,
        "active_jobs_preserved": True,
        "activity_tracked": activity_tracked,
        "profile": profile,
        "scope": "current_viewer_only",
    }


# ==========================================
# --- PERSONAL SAVED-FOR-LATER SIGNALS ---
# ==========================================
@app.get("/viewer/saved")
def get_personal_saved(request: Request):
    profile = get_profile_for_request(request)
    items = general_news_items(get_viewer_saved_items(request, profile))
    return {
        "status": "success",
        "items": apply_learned_regions(items, profile),
        "count": len(items),
        "profile": profile,
        "scope": "current_viewer_only",
        "affects_ranking": True,
        "follow_window_days": 30,
    }


@app.post("/viewer/saved")
def save_for_current_viewer(
    request: Request,
    payload: dict = Body(...),
    response: Response = None,
):
    profile = get_profile_for_request(request)
    client_ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    fingerprint = str(payload.get("_tracking_fingerprint") or "unknown")
    article_payload = {
        key: value
        for key, value in payload.items()
        if key != "_tracking_fingerprint"
    }
    article_key = _article_identity(article_payload)
    if not article_key:
        raise HTTPException(status_code=400, detail="An article title or link is required.")

    changed = False
    with viewer_saved_lock:
        store = load_viewer_saved_store()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        viewer_store = store.setdefault(viewer_key, {})
        items = viewer_store.setdefault(profile, [])
        existing = next(
            (
                item
                for item in items
                if str(item.get("article_key") or _article_identity(item))
                == article_key
            ),
            None,
        )
        if existing is None:
            entry = dict(article_payload)
            entry["article_key"] = article_key
            entry["saved_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            entry["saved_scope"] = "current_viewer_only"
            items.insert(0, entry)
            changed = True
        if changed or migrated:
            save_viewer_saved_store(store)

    activity_tracked = False
    if changed:
        # The saved-store write succeeded; only distinct new story follows count.
        record_discovery_hunt(request, "story_followed", article_key=article_key)
        activity_detail = {
            key: article_payload.get(key)
            for key in (
                "title", "link", "url", "canonical_link", "source", "src",
                "category", "region", "keywords", "keywords_found",
                "matched_keywords", "matched_terms", "entities", "article_intent",
                "intent", "cluster_id",
            )
            if article_payload.get(key) not in (None, "", [])
        }
        activity_detail["article_key"] = article_key
        activity_detail["screen"] = "saved_endpoint"
        activity_tracked = record_usage_best_effort(
            client_ip,
            profile,
            fingerprint,
            "save_for_later",
            json.dumps(activity_detail, ensure_ascii=False),
            browser_key=getattr(request.state, "private_viewer_key", None),
        )
        record_recommendation_best_effort(
            request,
            response or Response(),
            "save_for_later",
            activity_detail,
            event_id=str(payload.get("recommendation_event_id") or ""),
            occurred_at=str(payload.get("occurred_at") or ""),
        )

    return {
        "status": "success",
        "saved": True,
        "changed": changed,
        "activity_tracked": activity_tracked,
        "count": len(items),
        "profile": profile,
        "scope": "current_viewer_only",
        "affects_ranking": True,
        "follow_window_days": 30,
    }


@app.post("/viewer/saved/remove")
def remove_saved_for_current_viewer(
    request: Request,
    payload: dict = Body(...),
    response: Response = None,
):
    profile = get_profile_for_request(request)
    client_ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    fingerprint = str(payload.get("_tracking_fingerprint") or "unknown")
    target_key = str(payload.get("article_key") or _article_identity(payload))
    if not target_key:
        raise HTTPException(status_code=400, detail="An article title or link is required.")

    with viewer_saved_lock:
        store = load_viewer_saved_store()
        viewer_key, migrated = claim_legacy_private_bucket(store, request)
        viewer_store = store.setdefault(viewer_key, {})
        items = viewer_store.get(profile, [])
        remaining = [
            item
            for item in items
            if str(item.get("article_key") or _article_identity(item))
            != target_key
        ]
        viewer_store[profile] = remaining
        changed = len(remaining) != len(items)
        if changed or migrated:
            save_viewer_saved_store(store)

    activity_tracked = False
    if changed:
        removal_detail = {
            "article_key": target_key,
            "title": payload.get("title", ""),
            "link": payload.get("link") or payload.get("url", ""),
            "source": payload.get("source", ""),
            "screen": "saved_endpoint",
        }
        activity_tracked = record_usage_best_effort(
            client_ip,
            profile,
            fingerprint,
            "save_for_later_remove",
            json.dumps(
                removal_detail,
                ensure_ascii=False,
            ),
            browser_key=getattr(request.state, "private_viewer_key", None),
        )
        record_recommendation_best_effort(
            request,
            response or Response(),
            "save_for_later_remove",
            removal_detail,
            event_id=str(payload.get("recommendation_event_id") or ""),
            occurred_at=str(payload.get("occurred_at") or ""),
        )

    return {
        "status": "success",
        "saved": False,
        "changed": changed,
        "activity_tracked": activity_tracked,
        "count": len(remaining),
        "profile": profile,
        "scope": "current_viewer_only",
        "affects_ranking": True,
        "follow_window_days": 30,
    }


@app.get("/viewer/personalization")
def get_viewer_personalization(request: Request):
    profile = get_profile_for_request(request)
    viewer_key = get_private_viewer_key(request) if knox_enabled() else get_viewer_key(get_client_ip(request))
    return {
        "status": "success",
        "profile": profile,
        "scope": "current_viewer_only",
        **PERSONALIZATION_SERVICE.summary(viewer_key, profile),
    }


@app.post("/viewer/personalization/reset")
def reset_viewer_personalization(request: Request):
    profile = get_profile_for_request(request)
    viewer_key = get_private_viewer_key(request) if knox_enabled() else get_viewer_key(get_client_ip(request))
    removed = PERSONALIZATION_SERVICE.reset(viewer_key, profile)
    return {
        "status": "success",
        "removed_events": removed,
        "profile": profile,
        "scope": "current_viewer_only",
        "saved_signals_preserved": True,
    }


@app.get("/not-interested")
def get_not_interested(request: Request):
    profile = get_active_profile_name(request)
    with not_interested_lock:
        store = load_not_interested_store(request)
    return {"status": "success", "items": apply_learned_regions(store, profile), "count": len(store), "expiry_hours": NOT_INTERESTED_EXPIRY_HOURS, "profile": profile}


@app.post("/not-interested/restore")
def restore_from_not_interested(request: Request, background_tasks: BackgroundTasks, payload: dict = Body(...)):
    profile = get_active_profile_name(request)
    title = str(payload.get("title", "")).strip()
    if not title:
        raise HTTPException(status_code=400, detail="An article title is required.")

    store_before = []
    try:
        with not_interested_lock, briefing_lock:
            store_before = load_not_interested_store(request)
            article_to_restore = None
            remaining = []
            normalized_title = title.casefold()
            for item in store_before:
                if str(item.get("title", "")).strip().casefold() == normalized_title:
                    article_to_restore = dict(item)
                else:
                    remaining.append(item)

            if not article_to_restore:
                raise HTTPException(status_code=404, detail="Article not found in Not Interested")

            article_to_restore.pop("rejected_at", None)
            article_to_restore.pop("rejected_by", None)
            article_to_restore = apply_learned_region(article_to_restore, profile)
            latest = get_latest_briefing_file_for_profile(profile)
            if latest:
                briefing_before = _load_briefing_items(latest)
            else:
                history_dir = get_profile_history_dir(profile)
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                latest = os.path.join(history_dir, f"briefing_{timestamp}.json")
                briefing_before = []
            briefing_after = list(briefing_before)
            briefing_restored = not any(
                str(item.get("title", "")).strip().casefold() == normalized_title
                for item in briefing_after
            )
            if briefing_restored:
                briefing_after.insert(0, article_to_restore)

            save_not_interested_store(remaining, request)
            try:
                if briefing_restored:
                    _save_briefing_items(latest, briefing_after)
            except Exception as error:
                rollback_error = None
                try:
                    save_not_interested_store(store_before, request)
                except Exception as rollback:
                    rollback_error = rollback
                _paired_state_failure("restore", error, rollback_error)
    except HTTPException:
        raise
    except Exception as error:
        _paired_state_failure("restore", error)

    summary = article_to_restore.get("master_summary", "")
    keywords = article_to_restore.get("keywords_found", [])
    try:
        save_training_vote(keywords, summary, "interested", article_to_restore.get("title", ""), profile)
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail={
                "status": "partial",
                "operation": "restore",
                "state": "content_committed_training_pending",
                "recoverable": True,
                "message": "The article was restored, but its learning vote could not be saved. Refresh before retrying.",
                "cause": str(error),
            },
        ) from error

    print(f"Restored: {title[:60]}. Counter-vote saved. Triggering retrain...")
    background_tasks.add_task(enqueue_bouncer_retrain, profile)
    return {
        "status": "success",
        "message": "Restored to the shared briefing",
        "article": article_to_restore,
        "count": len(remaining),
        "briefing_restored": briefing_restored,
        "profile": profile,
        "retrain_scheduled": True,
    }


# ==========================================
# --- USAGE TRACKING ENDPOINTS ---
# ==========================================
def record_usage_activity(ip, profile, fingerprint, action, detail="", *, browser_key=None, event_id=None):
    """Persist one authoritative activity event.

    Save/remove endpoints call this only after their JSON state actually
    changes. The public /track endpoint also uses it for ordinary UI events.
    Raw IP addresses are never written to the tracker.
    """

    if not action:
        return False

    employee_mode = knox_enabled()
    if employee_mode and not is_knox_principal(browser_key):
        return False
    # Legacy tracker uses the same canonical employee key for all of their
    # devices in Knox mode; its old schema is retained for historical reports.
    team_owner = None if employee_mode else get_team_owner_for_ip(ip)
    identity_key = browser_key if employee_mode else get_viewer_key(ip)
    device_id = browser_key if employee_mode else get_device_id(ip, fingerprint or "unknown")
    employee_profile = load_viewer_profiles().get(browser_key, {}) if employee_mode else {}
    employee_label = employee_profile.get("knox_id", "") or "Authenticated employee"
    today = get_today()
    try:
        event_detail = json.loads(detail) if detail else ""
    except (TypeError, ValueError):
        event_detail = detail

    with tracker_lock:
        tracker = load_tracker()

        if device_id not in tracker:
            tracker[device_id] = {
                "ip_hash": "" if employee_mode else identity_key,
                "viewer_principal": browser_key or "",
                "fingerprint": "" if employee_mode else fingerprint or "unknown",
                "profile": profile,
                "owner": employee_label if employee_mode else team_owner or "Unknown",
                "known_team_member": employee_mode or bool(team_owner),
                "display_name": employee_label if employee_mode else get_viewer_profile(ip).get(
                    "display_name", team_owner or "Unknown"
                ),
                "first_seen": today,
                "last_seen": today,
                "activity": {},
            }

        device = tracker[device_id]
        device["last_seen"] = today
        device["ip_hash"] = "" if employee_mode else identity_key
        device["viewer_principal"] = browser_key or ""
        device.pop("ip", None)
        device["profile"] = profile
        device["owner"] = employee_label if employee_mode else team_owner or "Unknown"
        device["known_team_member"] = employee_mode or bool(team_owner)
        device["display_name"] = employee_label if employee_mode else get_viewer_profile(ip).get(
            "display_name",
            team_owner or device.get("display_name", "Unknown"),
        )
        device.setdefault("activity", {})
        if today not in device["activity"]:
            device["activity"][today] = get_empty_day()

        day = device["activity"][today]
        day.setdefault("action_counts", {})
        day.setdefault("events", [])
        supported_actions = {
            "page_load",
            "search",
            "article_click",
            "dossier_open",
            "dossier_dwell",
            "source_open",
            "why_this_story_open",
            "vote",
            "vote_interested",
            "vote_not_interested",
            "save_for_later",
            "save_for_later_remove",
            "export",
            "draft_export",
            "briefing_view",
            "heartbeat",
            "voc_feedback",
            "select",
            "batch_select",
            "approve",
            "hide_personal",
            "restore_personal_hidden",
            "remove_selected",
            "remove_approved",
            "add_source",
            "personal_briefing_submit",
            "personal_briefing_open",
            "personal_briefing_export",
            "personal_briefing_clear",
            "archive_import",
        }
        if action not in supported_actions:
            return False
        day["action_counts"][action] = (
            int(day["action_counts"].get(action, 0)) + 1
        )
        day["events"].append(
            {
                "timestamp": datetime.datetime.now().isoformat(
                    timespec="seconds"
                ),
                "action": action,
                "detail": event_detail,
            }
        )
        day["events"] = day["events"][-500:]
        if action == "page_load":
            day["page_loads"] = day.get("page_loads", 0) + 1
        elif action == "search":
            day.setdefault("searches", [])
            if detail and detail not in day["searches"]:
                day["searches"].append(detail)
        elif action in {"article_click", "dossier_open"}:
            day["articles_clicked"] = day.get("articles_clicked", 0) + 1
        elif action == "vote_interested":
            day["votes_interested"] = day.get("votes_interested", 0) + 1
        elif action == "vote_not_interested":
            day["votes_not_interested"] = day.get("votes_not_interested", 0) + 1
        elif action == "save_for_later":
            day["saved_for_later"] = day.get("saved_for_later", 0) + 1
        elif action == "save_for_later_remove":
            day["removed_from_saved"] = day.get("removed_from_saved", 0) + 1
        elif action in {"export", "draft_export"}:
            day.setdefault("exports", [])
            if detail and detail not in day["exports"]:
                day["exports"].append(detail)
        elif action == "briefing_view":
            day["briefing_views"] = day.get("briefing_views", 0) + 1
        elif action == "heartbeat":
            day["heartbeats"] = day.get("heartbeats", 0) + 1
        elif action == "voc_feedback":
            day.setdefault("voc_feedback", []).append(detail)
        elif action in {"select", "batch_select", "archive_import"}:
            increment = 1
            if action in {"batch_select", "archive_import"}:
                try:
                    payload = (
                        event_detail
                        if isinstance(event_detail, dict)
                        else {}
                    )
                    increment = max(1, int(payload.get("item_count", 1)))
                except (TypeError, ValueError):
                    increment = 1
            day["selections"] = day.get("selections", 0) + increment
        elif action == "approve":
            day["approvals"] = day.get("approvals", 0) + 1
        elif action == "hide_personal":
            day["personal_hides"] = day.get("personal_hides", 0) + 1
        elif action in {
            "restore_personal_hidden",
            "remove_selected",
            "remove_approved",
        }:
            day["workflow_removals"] = (
                day.get("workflow_removals", 0) + 1
            )
        elif action == "add_source":
            day["sources_added"] = day.get("sources_added", 0) + 1
        elif action == "vote":
            vote_value = str(detail or "").split(":", 1)[0].strip().lower()
            counter = (
                "votes_not_interested"
                if vote_value in {"down", "not_interested"}
                else "votes_interested"
            )
            day[counter] = day.get(counter, 0) + 1

        purge_old_entries(device)
        save_tracker(tracker)
    try:
        ACTIVITY_STORE.record(browser_key=browser_key, device_id=device_id,
                              action=action, profile=profile, detail=event_detail,
                              event_id=event_id)
    except Exception as error:
        print(f"[ANALYTICS] SQLite activity write failed: {type(error).__name__}", flush=True)
    try:
        if action == "batch_select" and isinstance(event_detail, dict):
            selected_items = event_detail.get("items", [])
            selected_items = selected_items if isinstance(selected_items, list) else []
            for selected_item in selected_items[:100]:
                PERSONALIZATION_SERVICE.record_event(
                    identity_key,
                    profile,
                    "select",
                    selected_item if isinstance(selected_item, dict) else None,
                )
        else:
            PERSONALIZATION_SERVICE.record_event(
                identity_key,
                profile,
                action,
                event_detail if isinstance(event_detail, dict) else None,
            )
    except Exception as personalization_error:
        print(
            f"[PERSONALIZATION] Could not record {action}: "
            f"{personalization_error}",
            flush=True,
        )
    return True


@app.post("/track")
def track_activity(request: Request, response: Response, payload: dict = Body(...)):
    ip = get_client_ip(request)
    profile = get_active_profile_name(request)
    fingerprint = payload.get("fingerprint", "unknown")
    action = payload.get("action", "")
    detail = payload.get("detail", "")
    try:
        parsed_detail = json.loads(detail) if isinstance(detail, str) else detail
    except (TypeError, ValueError):
        parsed_detail = {}
    parsed_detail = parsed_detail if isinstance(parsed_detail, dict) else {}
    event_id = str(payload.get("recommendation_event_id") or payload.get("event_id")
                   or parsed_detail.get("event_id") or "")[:160] or None
    if action == "engagement_intervals":
        browser_key = getattr(request.state, "private_viewer_key", None)
        intervals = parsed_detail.get("intervals")
        # Match the principal that originated this batch, including delayed retries.
        if (not browser_key or parsed_detail.get("principal") != browser_key
                or not isinstance(intervals, list) or len(intervals) > 64):
            raise HTTPException(status_code=400, detail="Invalid engagement batch")
        if not ACTIVITY_STORE.ready:
            return {"status": "ok", "tracked": False, "accepted": 0}
        try:
            accepted = ACTIVITY_STORE.record_engagement(browser_key, intervals)
            return {"status": "ok", "tracked": True, "accepted": accepted}
        except Exception as error:
            print(f"[ANALYTICS] Engagement write failed: {type(error).__name__}", flush=True)
            return {"status": "ok", "tracked": False, "accepted": 0}
    if isinstance(action, str) and action in CLIENT_ACTIVITY:
        tracked = record_browser_activity_best_effort(
            request, action, parsed_detail, event_id=event_id)
        return {"status": "ok", "tracked": tracked}
    # A legacy search record must not retain query text if search history is off.
    if action == "search":
        try:
            from news_scrapper.recommendation.router import REPOSITORY
            remember = bool(REPOSITORY.read(get_private_viewer_key(request))
                            .get("preferences", {}).get("remember_search_history", True))
        except Exception:
            remember = False
        if not remember:
            detail, parsed_detail = "", {}
    tracked = record_usage_activity(ip, profile, fingerprint, action, detail,
                                    browser_key=getattr(request.state, "private_viewer_key", None),
                                    event_id=event_id)
    recommendation = record_recommendation_best_effort(
        request,
        response,
        action,
        parsed_detail,
        event_id=str(
            payload.get("recommendation_event_id")
            or payload.get("event_id")
            or parsed_detail.get("event_id")
            or ""
        ),
        occurred_at=str(payload.get("occurred_at") or parsed_detail.get("occurred_at") or ""),
        active_ms=payload.get("active_ms") or parsed_detail.get("active_ms") or 0,
        visible_ratio=payload.get("visible_ratio") or parsed_detail.get("visible_ratio") or 0.0,
    )
    return {"status": "ok", "tracked": tracked, "recommendation": recommendation}


@app.get("/analytics/access")
def get_analytics_access(request: Request):
    ip = get_client_ip(request)
    allowed = capability_service.has_capability(request, "analytics.view")
    if knox_enabled():
        employee = get_signed_viewer_display_name(request)
        return {"allowed": allowed, "owner": employee, "known_team_member": True,
                "viewer": {"display_name": employee, "knox_id": employee,
                           "principal": get_private_viewer_key(request)}}
    viewer = get_viewer_profile(ip)

    return {
        "allowed": allowed,
        "ip": ip,
        "owner": get_team_owner_for_ip(ip) or "Unknown",
        "known_team_member": bool(get_team_owner_for_ip(ip)),
        "viewer": {
            "display_name": viewer.get("display_name", get_team_owner_for_ip(ip) or ""),
            "email": viewer.get("email", ""),
            "ip": ip,
            "ip_hash": get_viewer_key(ip),
        },
    }


@app.get("/viewer/profile")
def read_viewer_profile(request: Request):
    if knox_enabled():
        principal = get_private_viewer_key(request)
        employee = request.state.knox_id
        _register_knox_profile(request)
        return {"status": "success", "principal": principal, "knox_id": employee,
                "display_name": employee, "email": "", "identity_mode": identity_mode()}
    ip = get_client_ip(request)
    principal = get_private_viewer_key(request)
    profiles = load_viewer_profiles()
    legacy_key = get_viewer_key(ip)
    legacy = profiles.get(legacy_key) or {}
    claimed_elsewhere = any(
        key not in {principal, legacy_key}
        and profile.get("legacy_ip_principal") == legacy_key
        for key, profile in profiles.items()
    )
    viewer = profiles.get(principal) or ({} if claimed_elsewhere else legacy)
    return {
        "status": "success",
        "ip": ip,
        "display_name": viewer.get("display_name", "" if claimed_elsewhere else get_team_owner_for_ip(ip) or ""),
        "email": viewer.get("email", ""),
        "principal": principal,
    }


@app.post("/viewer/profile")
def update_viewer_profile(request: Request, payload: dict = Body(...)):
    if knox_enabled():
        raise HTTPException(403, "Employee identity is managed by Sampark.")
    display_name = str(payload.get("display_name", "")).strip()
    email = str(payload.get("email", "")).strip()
    if len(display_name) < 2:
        raise HTTPException(status_code=400, detail="Display name must contain at least two characters.")
    ip = get_client_ip(request)
    viewer_key = get_private_viewer_key(request)
    legacy_viewer_key = get_viewer_key(ip)
    with tracker_lock:
        profiles = load_viewer_profiles()
        previous = profiles.get(viewer_key) or profiles.get(legacy_viewer_key) or {}
        previous_name = str(previous.get("display_name", "")).strip()
        # A browser may retain the name it inherited from its legacy IP profile.
        # Keep that rollback row, but another browser's claimed name still wins
        # the uniqueness check, including browsers behind the same NAT.
        owned_keys = {viewer_key}
        legacy = profiles.get(legacy_viewer_key) or {}
        if (
            legacy_viewer_key != viewer_key
            and str(legacy.get("display_name", "")).strip().casefold() == display_name.casefold()
            and (
                (profiles.get(viewer_key) or {}).get("legacy_ip_principal") == legacy_viewer_key
                or not any(
                    key not in {viewer_key, legacy_viewer_key}
                    and profile.get("legacy_ip_principal") == legacy_viewer_key
                    for key, profile in profiles.items()
                )
            )
        ):
            owned_keys.add(legacy_viewer_key)
        duplicate = next((profile for key, profile in profiles.items() if key not in owned_keys and str(profile.get("display_name", "")).casefold() == display_name.casefold()), None)
        if duplicate:
            raise HTTPException(status_code=409, detail="That display name is already in use. Please choose another one.")
        profiles[viewer_key] = {
            "display_name": display_name,
            "email": email,
            "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "legacy_ip_principal": legacy_viewer_key,
        }
        save_viewer_profiles(profiles)
        tracker = load_tracker()
        for device in tracker.values():
            if device.get("ip_hash") in {viewer_key, legacy_viewer_key} or device.get("ip") == ip:
                device["display_name"] = display_name
                device["owner"] = display_name
                device["viewer_principal"] = viewer_key
                device["ip_hash"] = legacy_viewer_key
                device.pop("ip", None)
        save_tracker(tracker)
        refresh_workflow_identity(legacy_viewer_key, previous_name, display_name)
    return {
        "status": "success",
        "display_name": display_name,
        "email": email,
        "principal": viewer_key,
    }


def _analytics_v2_access(request, individual=False):
    capability_service.require_capability(request, "analytics.view")
    if individual:
        capability_service.require_capability(request, "analytics.users.view")
    if not ACTIVITY_STORE.ready:
        raise HTTPException(status_code=503, detail="Analytics activity store unavailable")


def _analytics_v2_report(request, first, last, *, individual=False, viewer_id=None,
                         limit=100, offset=0, action=None):
    from news_scrapper.analytics_reporting import report
    from news_scrapper.activity_store import digest
    _analytics_v2_access(request, individual)
    profiles = load_viewer_profiles()
    current_ids = None
    if knox_enabled():
        current_ids = {"browser:" + digest(principal) for principal, profile in profiles.items()
                       if is_knox_principal(principal) and isinstance(profile, dict) and profile.get("knox_id")}
    try:
        result = report(ACTIVITY_STORE, first, last, viewer_id=viewer_id,
                        include_viewers=individual, limit=limit, offset=offset, action=action,
                        current_viewer_ids=current_ids)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if individual:
        # Exact signed-principal matches only. Never join by IP or infer a person.
        names = {}
        for principal, profile in profiles.items():
            if isinstance(profile, dict) and profile.get("display_name"):
                names["browser:" + digest(principal)] = (str(profile["display_name"])[:200], profile.get("identity_source") or "self_reported")
        for record in capability_service.list_principals():
            if record.get("principal") and record.get("display_name"):
                names.setdefault("browser:" + digest(record["principal"]), (
                    str(record.get("knox_id") or record["display_name"])[:200], "administrator_label"))
        for row in result.get("viewers", []):
            label, provenance = names.get(row["viewer_id"], ("Browser " + row["viewer_id"].split(":")[-1][:8], "pseudonymous"))
            row.update(display_name=label, name_source=provenance)
        record_browser_activity_best_effort(request, "analytics_individual_access",
            {"target": viewer_id or "viewer_list", "from": result["from"], "to": result["to"]})
    return result


@app.get("/analytics/v2/overview")
def analytics_v2_overview(request: Request, response: Response, first: str = Query(None),
                          last: str = Query(None)):
    response.headers["Cache-Control"] = "no-store"
    return _analytics_v2_report(request, first, last)


@app.get("/analytics/v2/users")
def analytics_v2_users(request: Request, response: Response, first: str = Query(None),
                       last: str = Query(None), offset: int = Query(0, ge=0, le=100000),
                       limit: int = Query(100, ge=1, le=200), q: str = Query("", max_length=200)):
    response.headers["Cache-Control"] = "no-store"
    result = _analytics_v2_report(request, first, last, individual=True)
    needle = q.casefold().strip()
    viewers = [row for row in result["viewers"] if not needle or
               needle in row["display_name"].casefold() or needle in row["viewer_id"]]
    return {"from": result["from"], "to": result["to"], "viewers": viewers[offset:offset+limit],
            "total": len(viewers), "offset": offset, "limit": limit}


@app.get("/analytics/v2/users/{viewer_id}")
def analytics_v2_user(viewer_id: str, request: Request, response: Response,
                      first: str = Query(None), last: str = Query(None),
                      limit: int = Query(100, ge=1, le=200),
                      offset: int = Query(0, ge=0, le=100000),
                      action: str = Query(None, max_length=80)):
    response.headers["Cache-Control"] = "no-store"
    return _analytics_v2_report(request, first, last, individual=True, viewer_id=viewer_id,
                                limit=limit, offset=offset, action=action)


@app.get("/analytics")
def get_analytics(request: Request, key: str = Query(None)):
    ip = require_analytics_access(request, key)

    tracker = load_tracker()
    today = get_today()
    summary = []

    for device_id, device in tracker.items():
        activity = device.get("activity", {})
        total_loads = sum(d.get("page_loads", 0) for d in activity.values())
        total_searches = sum(len(d.get("searches", [])) for d in activity.values())
        total_clicks = sum(d.get("articles_clicked", 0) for d in activity.values())
        total_votes = sum(d.get("votes_interested", 0) + d.get("votes_not_interested", 0) for d in activity.values())
        total_exports = sum(len(d.get("exports", [])) for d in activity.values())
        total_heartbeats = sum(d.get("heartbeats", 0) for d in activity.values())
        total_voc = sum(len(d.get("voc_feedback", [])) for d in activity.values())
        action_counts = {}
        for day_data in activity.values():
            for action, count in day_data.get("action_counts", {}).items():
                action_counts[action] = (
                    action_counts.get(action, 0) + int(count)
                )
        today_data = activity.get(today, get_empty_day())
        active_days = len([d for d in activity.values() if d.get("page_loads", 0) > 0])

        engagement = (total_clicks * 3 + total_votes * 5 + total_searches * 4 + total_exports * 10 + total_heartbeats * 1)

        summary.append({
            "device_id": device_id,
            "ip": f"hashed:{str(device.get('ip_hash', 'unknown'))[:12]}",
            "ip_hash": device.get("ip_hash", "unknown"),
            "owner": device.get("display_name") or device.get("owner", "Unknown"),
            "display_name": device.get("display_name") or device.get("owner", "Unknown"),
            "known_team_member": bool(device.get("known_team_member")),
            "profile": device.get("profile", DEFAULT_PROFILE),
            "first_seen": device.get("first_seen", ""),
            "last_seen": device.get("last_seen", ""),
            "active_days": active_days,
            "today": today_data,
            "totals": {
                "page_loads": total_loads,
                "searches": total_searches,
                "articles_clicked": total_clicks,
                "votes": total_votes,
                "exports": total_exports,
                "minutes_approx": total_heartbeats,
                "voc_feedback": total_voc,
                "actions": action_counts,
            },
            "engagement_score": engagement,
            "daily": activity,
        })

    summary.sort(key=lambda x: x["engagement_score"])
    known_count = sum(1 for device in summary if device.get("known_team_member"))
    individual = capability_service.has_capability(request, "analytics.users.view")
    aggregate_actions = {}
    for device in summary:
        for action, count in device["totals"]["actions"].items():
            aggregate_actions[action] = aggregate_actions.get(action, 0) + count
    if not individual:
        return {"status": "success", "date": today, "device_count": len(summary),
                "known_team_member_count": known_count, "unknown_device_count": len(summary) - known_count,
                "actions": aggregate_actions, "totals": {
                    name: sum(d["totals"].get(name, 0) for d in summary)
                    for name in ("page_loads", "searches", "articles_clicked", "votes", "exports", "minutes_approx", "voc_feedback")}}
    return {
        "status": "success",
        "device_count": len(summary),
        "known_team_member_count": known_count,
        "unknown_device_count": len(summary) - known_count,
        "date": today,
        "viewer": ({"knox_id": get_signed_viewer_display_name(request), "owner": get_signed_viewer_display_name(request)}
                   if knox_enabled() else {"ip": ip, "owner": get_team_owner_for_ip(ip) or "Unknown"}),
        "team_ip_map": {} if knox_enabled() else TEAM_IP_MAP,
        "devices": summary,
    }


# ==========================================
# --- MANUAL CRAWL ENDPOINT (STREAMING) ---
# ==========================================
@app.get("/crawl")
async def crawl(
    request: Request,
    keywords: str = Query(None),
    from_date: str = Query(None),
    to_date: str = Query(None),
    target_sites: str = Query("All"),
    session_id: str = Query(None),
):
    capability_service.require_capability(request, "crawl.run")
    REQUEST_LIMITER.check(
        "crawl.run", request_rate_identity(request), limit=3, window_seconds=60 * 60
    )
    sweep_orphan_runtime_files(
        NEWS_RUNTIME_DIR,
        active_job_ids=set(active_jobs),
    )
    profile = get_profile_for_request(request)
    sites_file = get_sites_file_for_profile(profile)
    effective_keywords = keywords or get_profile_config(profile)["keywords"]
    job_id = secrets.token_hex(8)
    output_file = os.path.join(ROOT_DIR, f"ui_results_{job_id}.json")
    cluster_file = os.path.join(ROOT_DIR, f"clustered_results_{job_id}.json")

    with scheduler_lock:
        blocked_by_scheduler = SCHEDULER_STATUS["is_active"] or scheduler_manual_requested
        active_jobs[job_id] = {
            "status": "blocked" if blocked_by_scheduler else "queued",
            "keywords": effective_keywords,
            "started_at": datetime.datetime.now().isoformat(),
            "profile": profile,
        }

    def event_stream():
        live_item_prefix = "SENSE_STREAM_ITEM:"

        def sse_event(event_name, payload):
            return (
                f"event: {event_name}\n"
                f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            )

        def live_article_key(article):
            return (
                str(article.get("link") or article.get("url") or "").strip()
                or str(article.get("title") or "").strip().lower()
            )

        def prepare_live_card(raw_article):
            article = dict(raw_article or {})
            title = str(article.get("title", "")).strip()
            summary = get_bouncer_summary_from_item(article)
            keywords_found = article.get("keywords_found", [])

            decision = bouncer_decision(
                title,
                summary,
                keywords_found,
                profile=profile,
            )

            if not decision["keep"]:
                log_dropped_article(
                    title,
                    summary,
                    keywords_found,
                    decision,
                    profile=profile,
                    article=raw_article,
                )
                return None, decision

            source_name = str(article.get("source") or "Unknown").strip() or "Unknown"
            article = attach_bouncer_metadata(article, decision)
            article["profile"] = profile
            article["bouncer_stage"] = "manual_live"
            article["master_summary"] = (
                article.get("master_summary")
                or article.get("summary")
                or article.get("snippet")
                or summary
                or title
            )
            article["ppt_summary"] = article.get("ppt_summary") or article["master_summary"]
            article["full_contents"] = (
                article.get("full_contents")
                or article.get("full_content")
                or article.get("master_summary")
                or ""
            )
            article["source_count"] = int(article.get("source_count") or 1)
            article["importance_score"] = int(article.get("importance_score") or 50)
            article["category"] = assign_category(
                title,
                article.get("master_summary", "") or article.get("snippet", ""),
            )

            if not article.get("sources"):
                article["sources"] = [
                    {
                        "name": source_name,
                        "link": article.get("link") or article.get("url") or "#",
                        "date": article.get("date", ""),
                    }
                ]

            article.update(apply_learned_region(article, profile))

            return article, decision

        if blocked_by_scheduler:
            yield f"data: {json.dumps({'type': 'error', 'message': 'The scheduled briefing is running now. Please start the deep scan again when it completes.'})}\n\n"
            return

        if not crawl_semaphore.acquire(blocking=False):
            yield f"data: {json.dumps({'type': 'error', 'message': 'Server is at capacity. Please wait a moment and try again.'})}\n\n"
            with scheduler_lock:
                active_jobs[job_id]["status"] = "error"
            return

        process = None
        streamed_count = 0
        live_articles = []
        live_seen_keys = set()
        live_dropped_count = 0
        live_low_priority_count = 0
        discovered_candidate_count = 0

        try:
            with scheduler_lock:
                active_jobs[job_id]["status"] = "running"
            capabilities = resolve_pipeline_capabilities()
            yield f"data: {json.dumps({'type': 'job_started', 'job_id': job_id, 'profile': profile})}\n\n"
            yield f"data: {json.dumps({'type': 'status', 'message': f'Using {profile} profile'})}\n\n"
            yield f"data: {json.dumps({'type': 'status', 'message': 'Pipeline preflight selected ' + capabilities['mode'] + '.'})}\n\n"
            yield f"data: {json.dumps({'type': 'status', 'message': 'Deploying Spider...'})}\n\n"

            cmd = [
                sys.executable, "-m", "scrapy", "crawl", "news_spider",
                "-a", f"keyword={effective_keywords}",
                "-a", f"from_date={from_date}",
                "-a", f"to_date={to_date}",
                "-a", f"target_sites={target_sites}",
                "-a", f"sites_file={sites_file}",
                "-a", f"discovery_only={'true' if capabilities['discovery_only'] else 'false'}",
                "-s", f"ROBOTSTXT_OBEY={'True' if SCRAPY_ROBOTSTXT_OBEY else 'False'}",
                "-s", "USER_AGENT=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "-s", "TWISTED_REACTOR=twisted.internet.asyncioreactor.AsyncioSelectorReactor",
                "-O", output_file,
            ]
            spider_cwd = str(NEWS_CRAWLER_DIR)

            process_env = os.environ.copy()
            process_env["SENSE_STREAM_ITEMS"] = "1"
            process_env["PYTHONIOENCODING"] = "utf-8"

            process = subprocess.Popen(
                cmd, cwd=spider_cwd,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, universal_newlines=True,
                encoding="utf-8", errors="replace",
                env=process_env,
                close_fds=CLOSE_FDS,
            )

            try:
                for line in process.stdout:
                    line = line.strip()
                    if not line: continue

                    if line.startswith(live_item_prefix):
                        try:
                            raw_article = json.loads(line[len(live_item_prefix):])
                            if capabilities["web_search"]:
                                discovered_candidate_count += 1
                                if discovered_candidate_count == 1 or discovered_candidate_count % 10 == 0:
                                    yield f"data: {json.dumps({'type': 'status', 'message': f'Discovered {discovered_candidate_count} matching article URL(s); Samsung extraction starts after discovery.'})}\n\n"
                                continue
                            key = live_article_key(raw_article)

                            if key and key in live_seen_keys:
                                continue

                            if key:
                                live_seen_keys.add(key)

                            live_card, decision = prepare_live_card(raw_article)

                            if live_card:
                                live_articles.append(live_card)
                                streamed_count += 1

                                if decision.get("decision") == "low_priority":
                                    live_low_priority_count += 1

                                if streamed_count == 1:
                                    yield f"data: {json.dumps({'type': 'status', 'message': 'First bouncer-approved card streamed while crawler is still running.'})}\n\n"
                                elif streamed_count % 10 == 0:
                                    yield f"data: {json.dumps({'type': 'status', 'message': f'Live stream: {streamed_count} cards approved so far.'})}\n\n"

                                if not is_regional_newsroom_only(live_card):
                                    yield sse_event("card", {"card": live_card})
                            else:
                                live_dropped_count += 1
                                print(
                                    f"[LIVE-BOUNCER:{profile}] Dropped: "
                                    f"{str(raw_article.get('title', ''))[:90]} "
                                    f"(score={decision.get('score')})",
                                    flush=True,
                                )

                        except Exception as e:
                            print(f"[LIVE-STREAM] Item parse/filter error: {e}", flush=True)

                        continue

                    sys.stdout.write(f"{line}\n")
                    sys.stdout.flush()
                    if "LOG:" in line:
                        yield f"data: {json.dumps({'type': 'status', 'message': line.split('LOG:', 1)[1].strip()})}\n\n"
                    elif "item_scraped_count" in line:
                        yield f"data: {json.dumps({'type': 'status', 'message': 'Gathering Intelligence...'})}\n\n"
                process.wait()
            finally:
                if process and process.stdout:
                    process.stdout.close()

            if capabilities["web_search"] and os.path.exists(output_file):
                try:
                    with open(output_file, "r", encoding="utf-8") as f:
                        raw_data = json.load(f)
                    yield f"data: {json.dumps({'type': 'status', 'message': f'Extracting {len(raw_data)} discovered article(s) through Samsung Web Search at the configured safe rate.'})}\n\n"
                    enriched_data = enrich_raw_articles(
                        raw_data,
                        effective_keywords,
                        profile,
                        use_web_search=True,
                    )
                    yield f"data: {json.dumps({'type': 'status', 'message': 'Running AI Gatekeeper on extracted article text...'})}\n\n"
                    filtered_data, dropped_count, low_priority_count = run_bouncer_filter_on_items(
                        enriched_data, profile, "manual_enriched"
                    )
                    with open(output_file, "w", encoding="utf-8") as f:
                        json.dump(filtered_data, f, indent=4, ensure_ascii=False)
                    yield f"data: {json.dumps({'type': 'status', 'message': f'Samsung extraction and Gatekeeper complete. Kept {len(filtered_data)}; removed {dropped_count}; low priority kept {low_priority_count}.'})}\n\n"
                except Exception as e:
                    print(f"[PIPELINE:{profile}] Samsung extraction failed: {e}", flush=True)
                    raise
            else:
                # Local legacy flow: bouncer the crawler-extracted text first,
                # then apply optional Web Search enrichment.
                yield f"data: {json.dumps({'type': 'status', 'message': 'Running AI Gatekeeper...'})}\n\n"

                if live_articles:
                    with open(output_file, "w", encoding="utf-8") as f:
                        json.dump(live_articles, f, indent=4, ensure_ascii=False)

                    yield f"data: {json.dumps({'type': 'status', 'message': f'Live gatekeeper complete. Streamed {len(live_articles)} cards while crawling. Removed {live_dropped_count}. Low priority kept: {live_low_priority_count}.'})}\n\n"

                elif os.path.exists(output_file):
                    try:
                        with open(output_file, "r", encoding="utf-8") as f:
                            raw_data = json.load(f)

                        filtered_data, dropped_count, low_priority_count = run_bouncer_filter_on_items(
                            raw_data, profile, "manual_raw"
                        )

                        with open(output_file, "w", encoding="utf-8") as f:
                            json.dump(filtered_data, f, indent=4, ensure_ascii=False)

                        yield f"data: {json.dumps({'type': 'status', 'message': f'Gatekeeper done. Removed {dropped_count} articles. Low priority kept: {low_priority_count}.'})}\n\n"
                        print(f"Bouncer complete [{profile}]. Dropped {dropped_count} articles.", flush=True)
                    except Exception as e:
                        print(f"Bouncer error, skipping filter: {e}", flush=True)

                if os.path.exists(output_file):
                    try:
                        with open(output_file, "r", encoding="utf-8") as f:
                            enrichable = json.load(f)
                        enrichable = enrich_raw_articles(
                            enrichable,
                            effective_keywords,
                            profile,
                            use_web_search=False,
                        )
                        with open(output_file, "w", encoding="utf-8") as f:
                            json.dump(enrichable, f, indent=4, ensure_ascii=False)
                    except Exception as e:
                        print(f"[PIPELINE:{profile}] Raw enrichment failed: {e}", flush=True)
                        if WEB_SEARCH_REQUIRE_SUCCESS:
                            raise

            # ==========================================
            # PHASE 1: STREAM CARDS IN REAL-TIME
            # ==========================================
            yield f"data: {json.dumps({'type': 'status', 'message': 'Activating Fusion Engine...'})}\n\n"

            try:
                from news_scrapper.semantic_clustering import MinimalSemanticEngine
                engine = MinimalSemanticEngine(
                    load_summarizer=not capabilities["chat"]
                )

                if capabilities["chat"]:
                    yield f"data: {json.dumps({'type': 'status', 'message': 'Clustering extracted articles without local BART summarization...'})}\n\n"
                    engine.fuse(job_id=job_id, fast_mode=True)
                    yield f"data: {json.dumps({'type': 'status', 'message': 'Semantic clustering complete. Samsung Chat summarization starts next.'})}\n\n"
                elif live_articles:
                    yield f"data: {json.dumps({'type': 'status', 'message': 'Optimizing streamed cards into clustered events...'})}\n\n"
                    engine.fuse_cluster(job_id=job_id, fast_mode=False)
                    yield f"data: {json.dumps({'type': 'status', 'message': 'Optimization complete.'})}\n\n"
                else:
                    for event in engine.fuse_stream(job_id=job_id, fast_mode=False):
                        event["category"] = assign_category(
                            event.get("title", ""),
                            event.get("master_summary", "") or event.get("snippet", ""),
                        )
                        event["profile"] = profile
                        event.update(apply_learned_region(event, profile))
                        if not is_regional_newsroom_only(event):
                            yield sse_event("card", {"card": event})
                        streamed_count += 1

                    if streamed_count == 0:
                        yield f"data: {json.dumps({'type': 'status', 'message': 'No articles to process.'})}\n\n"
                    else:
                        yield f"data: {json.dumps({'type': 'status', 'message': f'All {streamed_count} cards streamed. Optimizing...'})}\n\n"

                    if streamed_count > 1:
                        yield f"data: {json.dumps({'type': 'status', 'message': 'Clustering duplicate stories...'})}\n\n"
                        engine.fuse_cluster(job_id=job_id, fast_mode=False)
                        yield f"data: {json.dumps({'type': 'status', 'message': 'Optimization complete.'})}\n\n"
                    else:
                        if os.path.exists(output_file):
                            with open(output_file, "r", encoding="utf-8") as f:
                                raw = json.load(f)
                            with open(cluster_file, "w", encoding="utf-8") as f:
                                json.dump(raw, f, indent=4, ensure_ascii=False)

            except Exception as e:
                print(f"Fusion streaming error: {e}", flush=True)
                yield f"data: {json.dumps({'type': 'status', 'message': 'Fusion Engine Error. Falling back...'})}\n\n"
                try:
                    fusion_fallback = subprocess.Popen(
                        [sys.executable, "-u", "-m", "news_scrapper.semantic_clustering", "--job-id", job_id],
                        cwd=str(PROJECT_ROOT),
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding="utf-8", errors="replace",
                        close_fds=CLOSE_FDS,
                    )
                    try:
                        for line in fusion_fallback.stdout:
                            line = line.strip()
                            sys.stdout.write(f"{line}\n")
                            sys.stdout.flush()
                            if "FUSION ENGINE:" in line:
                                yield f"data: {json.dumps({'type': 'status', 'message': line.split('FUSION ENGINE:', 1)[1].strip()})}\n\n"
                        fusion_fallback.wait()
                    finally:
                        if fusion_fallback and fusion_fallback.stdout:
                            fusion_fallback.stdout.close()
                except Exception as fallback_err:
                    print(f"Fallback fusion also failed: {fallback_err}", flush=True)

            # Load final results
            results = []
            if os.path.exists(cluster_file):
                with open(cluster_file, "r", encoding="utf-8") as f:
                    results = json.load(f)
            elif os.path.exists(output_file):
                with open(output_file, "r", encoding="utf-8") as f:
                    results = json.load(f)

            if results:
                results, final_dropped_count, final_low_priority_count = run_bouncer_filter_on_items(
                    results, profile, "manual_final"
                )
                for r in results:
                    r["category"] = assign_category(
                        r.get("title", ""),
                        r.get("master_summary", "") or r.get("snippet", ""),
                    )
                    r["profile"] = profile
                    r.update(apply_learned_region(r, profile))
                results = enrich_final_articles(
                    results,
                    profile,
                    use_chat=capabilities["chat"],
                )

            # Archive
            if results:
                yield f"data: {json.dumps({'type': 'status', 'message': 'Archiving Intelligence...'})}\n\n"
                learner.log_search_data(effective_keywords, results)
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                sid = session_id or "unknown"
                manual_path = os.path.join(get_profile_history_dir(profile), f"manual_{sid}_{timestamp}.json")
                with open(manual_path, "w", encoding="utf-8") as f:
                    json.dump(results, f, indent=4, ensure_ascii=False)
                print(f"Archived [{profile}]: manual_{sid}_{timestamp}.json", flush=True)

            with scheduler_lock:
                active_jobs[job_id]["status"] = "complete"

            # Keep the complete manual archive, but serve only general news.
            visible_results = general_news_items(results)
            if visible_results and streamed_count == 0:
                for item in visible_results:
                    yield sse_event("card", {"card": item})

            yield sse_event(
                "data",
                {
                    "results": visible_results,
                    "job_id": job_id,
                    "reclustered": True,
                    "profile": profile,
                },
            )

        finally:
            if process and process.poll() is None:
                process.terminate()
            crawl_semaphore.release()
            with scheduler_lock:
                active_jobs[job_id]["status"] = "complete"
            threading.Timer(300, cleanup_job_files, args=[output_file, cluster_file]).start()

    return StreamingResponse(event_stream(), media_type="text/event-stream")
