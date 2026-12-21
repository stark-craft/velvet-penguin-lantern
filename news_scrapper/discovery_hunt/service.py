"""Server-owned, one-shot discovery hunt state. Never part of corpus replication."""
from __future__ import annotations

from contextlib import closing, contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime
import hashlib
import logging
import os
from pathlib import Path
import sqlite3
import threading
import time


LOGGER = logging.getLogger(__name__)
WEEK_MS = 7 * 24 * 60 * 60 * 1000
TOTAL_MISSIONS = 5
TRUE = {"1", "true", "yes", "on"}
_STORES_LOCK = threading.Lock()
_STORES = {}


def now_ms():
    return int(time.time() * 1000)


def enabled(name):
    return os.environ.get(name, "").strip().lower() in TRUE


@dataclass(frozen=True)
class Window:
    start: int
    end: int
    preview: bool = False

    def active(self, now):
        return self.preview or self.start <= now < self.end


def normalize_knox_id(value):
    # Lazy import: recommendation.__init__ imports its router, which also
    # calls this module's best-effort hook. Avoid a package import cycle.
    from news_scrapper.recommendation.knox_identity import normalize_knox_id as normalize
    return normalize(value)


def configured_window():
    """Missing, invalid, disabled, or non-Knox configuration fails closed."""
    if not enabled("DISCOVERY_HUNT_ENABLED"):
        return None
    from news_scrapper.recommendation.knox_identity import identity_mode
    mode = identity_mode()
    if (
        mode == "knox_development"
        and os.environ.get("NEWSSCRAPPER_ENV", "").strip().lower() == "development"
        and enabled("DISCOVERY_HUNT_DEV_REPLAY")
    ):
        return Window(0, 0, True)
    if mode != "sampark_sso":
        return None
    try:
        start = datetime.fromisoformat(os.environ.get("DISCOVERY_HUNT_START_AT", "").replace("Z", "+00:00"))
        if start.tzinfo is None or start.utcoffset() is None:
            return None
        stamp = int(start.timestamp() * 1000)
        return Window(stamp, stamp + WEEK_MS)
    except (ValueError, OverflowError, OSError):
        return None


def store_for(window):
    from core.settings import NEWS_RUNTIME_DIR
    name = "discovery_hunt_dev.db" if window.preview else "discovery_hunt.db"
    path = (Path(NEWS_RUNTIME_DIR) / "discovery_hunt" / name).resolve()
    # One store per runtime/database in this process, not one per request.
    with _STORES_LOCK:
        if path not in _STORES:
            _STORES[path] = HuntStore(path)
        return _STORES[path]


class HuntStore:
    """Single launch, one row per verified employee, no campaign or score fields.

    Writers serialize simultaneous tabs, actions, and completion. Read snapshots
    use WAL and a deferred read transaction, so polling does not queue for the
    writer lock. Each operation still owns its own SQLite connection.
    A successful Like or Follow completes mission three. Only a new Follow
    stores a story digest; older rows remain compatible without a DB reset.
    """
    def __init__(self, path):
        self.path = Path(path)
        self._init_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._initialized = False

    def _connect(self):
        db = sqlite3.connect(str(self.path), timeout=5)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=5000")
            db.execute("PRAGMA synchronous=FULL")
            return db
        except BaseException:
            db.close()
            raise

    def initialize(self):
        if self._initialized:
            return
        with self._init_lock:
            if self._initialized:
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self._connect()) as db, db:
                mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if mode.lower() != "wal":
                    raise RuntimeError("Discovery Hunt requires SQLite WAL support")
                db.execute("BEGIN IMMEDIATE")
                db.execute("""CREATE TABLE IF NOT EXISTS participants (
                    knox_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK(status IN ('offered','playing','skipped','quit','completed')),
                    offered_at INTEGER NOT NULL,
                    started_at INTEGER,
                    ended_at INTEGER,
                    step INTEGER NOT NULL DEFAULT 0 CHECK(step BETWEEN 0 AND 5),
                    preferences_at INTEGER,
                    revision INTEGER NOT NULL DEFAULT 1
                )""")
                db.execute("""CREATE TABLE IF NOT EXISTS followed (
                    knox_id TEXT NOT NULL REFERENCES participants(knox_id) ON DELETE CASCADE,
                    article_digest TEXT NOT NULL,
                    followed_at INTEGER NOT NULL,
                    PRIMARY KEY(knox_id, article_digest)
                )""")
            self._initialized = True

    @contextmanager
    def transaction(self, *, write=True):
        self.initialize()
        # The deployment has one web process. Queue local writers before they
        # contend inside SQLite; the DB still arbitrates cross-process access.
        with (self._write_lock if write else nullcontext()):
            with closing(self._connect()) as db, db:
                if not write:
                    db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db

    @staticmethod
    def _row(db, employee):
        return db.execute("SELECT * FROM participants WHERE knox_id=?", (employee,)).fetchone()

    @staticmethod
    def _count(db, employee):
        return db.execute("SELECT count(*) FROM followed WHERE knox_id=?", (employee,)).fetchone()[0]

    @classmethod
    def _snapshot(cls, db, employee, window, now, *, show_intro=False):
        row = cls._row(db, employee)
        return {
            "available": window.active(now),
            "preview": window.preview,
            "show_intro": bool(show_intro and window.active(now)),
            "status": row["status"] if row else "unseen",
            "step": row["step"] if row else 0,
            "followed_count": cls._count(db, employee) if row else 0,
            "started_at": row["started_at"] if row else None,
            "ended_at": row["ended_at"] if row else None,
            "revision": row["revision"] if row else 0,
            "server_now": now,
            "ends_at": None if window.preview else window.end,
        }

    def state(self, employee, window, *, now=None):
        employee = normalize_knox_id(employee)
        with self.transaction(write=False) as db:
            now = now_ms() if now is None else now
            return self._snapshot(db, employee, window, now)

    def offer(self, employee, window, *, now=None):
        employee = normalize_knox_id(employee)
        with self.transaction() as db:
            now = now_ms() if now is None else now
            shown = False
            if window.active(now):
                shown = bool(db.execute(
                    "INSERT OR IGNORE INTO participants(knox_id,status,offered_at) VALUES(?, 'offered', ?)",
                    (employee, now),
                ).rowcount)
            return self._snapshot(db, employee, window, now, show_intro=shown)

    def transition(self, employee, window, action, *, now=None):
        employee = normalize_knox_id(employee)
        with self.transaction() as db:
            now = now_ms() if now is None else now
            if window.active(now):
                if action == "start":
                    db.execute("""UPDATE participants SET status='playing', started_at=?, revision=revision+1
                        WHERE knox_id=? AND status='offered'""", (now, employee))
                elif action == "skip":
                    db.execute("""UPDATE participants SET status='skipped', ended_at=?, revision=revision+1
                        WHERE knox_id=? AND status='offered'""", (now, employee))
                elif action == "quit":
                    db.execute("""UPDATE participants SET status='quit', ended_at=?, revision=revision+1
                        WHERE knox_id=? AND status='playing'""", (now, employee))
                else:
                    raise ValueError("Unknown transition")
            return self._snapshot(db, employee, window, now)

    def record(self, employee, window, event, *, article_key="", now=None):
        employee = normalize_knox_id(employee)
        with self.transaction() as db:
            now = now_ms() if now is None else now
            row = self._row(db, employee)
            if not window.active(now) or not row or row["status"] != "playing":
                return self._snapshot(db, employee, window, now)
            step = row["step"]
            advance = False
            if step == 0:
                if event == "preferences_saved":
                    db.execute("""UPDATE participants SET preferences_at=?, revision=revision+1
                        WHERE knox_id=?""", (now, employee))
                elif event == "personalized_feed" and row["preferences_at"] is not None:
                    advance = True
            elif step == 1 and event == "research_visited":
                advance = True
            elif step == 2 and event in {"story_followed", "story_liked"} and article_key:
                if event == "story_followed":
                    digest = hashlib.sha256(str(article_key).encode("utf-8")).hexdigest()
                    db.execute("INSERT OR IGNORE INTO followed VALUES(?,?,?)",
                               (employee, digest, now))
                advance = True
            elif step == 3 and event == "knox_launch":
                advance = True
            elif step == 4 and event == "sri_d_visited":
                advance = True
            if advance:
                if step + 1 == TOTAL_MISSIONS:
                    db.execute("""UPDATE participants SET step=5, status='completed', ended_at=?,
                        revision=revision+1 WHERE knox_id=?""", (max(now, row["started_at"]), employee))
                else:
                    db.execute("UPDATE participants SET step=step+1, revision=revision+1 WHERE knox_id=?", (employee,))
            return self._snapshot(db, employee, window, now)

    def replay(self, employee, window, *, now=None):
        """Explicit destructive reset, only of the isolated development row."""
        if not window.preview or self.path.name != "discovery_hunt_dev.db":
            raise PermissionError("Replay is restricted to development.")
        employee = normalize_knox_id(employee)
        with self.transaction() as db:
            now = now_ms() if now is None else now
            row = self._row(db, employee)
            revision = row["revision"] + 1 if row else 1
            db.execute("DELETE FROM participants WHERE knox_id=?", (employee,))
            db.execute("""INSERT INTO participants(knox_id,status,offered_at,revision)
                VALUES(?, 'offered', ?, ?)""", (employee, now, revision))
            return self._snapshot(db, employee, window, now, show_intro=True)

    def leaderboard(self, employee, window, *, now=None):
        employee = normalize_knox_id(employee)
        with self.transaction(write=False) as db:
            now = now_ms() if now is None else now
            if not window.active(now):
                return []
            return [dict(r) for r in db.execute("""
                WITH ranked AS (
                    SELECT knox_id, ended_at-started_at AS duration_ms,
                           ROW_NUMBER() OVER (
                               ORDER BY ended_at-started_at, ended_at, knox_id
                           ) AS rank
                    FROM participants WHERE status='completed'
                )
                SELECT * FROM ranked WHERE rank<=10 OR knox_id=?
                ORDER BY rank
            """, (employee,))]



def record_best_effort(request, event, *, article_key=""):
    """Only called after an existing authenticated product action succeeds.

    Hunt storage failures must never fail normal product requests. No user
    identifiers, article URLs, preferences, or recipient data enter logs.
    """
    try:
        window = configured_window()
        if not window or not window.active(now_ms()):
            return
        from news_scrapper.recommendation.knox_identity import knox_principal
        employee = getattr(request.state, "knox_id", "")
        principal = getattr(request.state, "private_viewer_key", "")
        if not employee or principal != knox_principal(employee):
            return
        store_for(window).record(employee, window, event, article_key=article_key)
    except Exception as error:
        # Older Python SQLite bindings omit sqlite_errorname. Classify only a
        # few safe messages; never log SQL/payloads, file paths or employee IDs.
        reason = ""
        if isinstance(error, sqlite3.OperationalError):
            if "locked" in str(error).lower() or "busy" in str(error).lower():
                reason = " (SQLite busy/locked)"
            else:
                reason = " (SQLite operational failure)"
        LOGGER.warning("Discovery hunt progress write failed: %s%s", type(error).__name__, reason)
