"""Versioned SQLite repository for completed unified briefings.

Stable public share IDs are separate from existing viewer identities.
"""
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
try:
    import sqlite3
except ImportError:  # Optional in legacy/embedded runtimes.
    sqlite3 = None
import threading
import time
import uuid

_BRIEFING = re.compile(r"briefing_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.json")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def article_identity(article):
    # Exact URL identity (URL paths may be case-sensitive). Never merge distinct
    # URLs just because their titles are identical. Preserve legacy fields.
    for field in ("canonical_link", "link", "url"):
        value = str(article.get(field) or "").strip()
        if value:
            return _digest(["url", value])
    for field in ("article_key", "article_id", "id"):
        value = str(article.get(field) or "").strip()
        if value:
            return _digest([field, value])
    title = str(article.get("title") or "").strip().casefold()
    source = str(article.get("src") or article.get("source") or "").strip().casefold()
    date = str(article.get("date") or article.get("published_at") or "")[:10]
    if title and source and date:
        return _digest(["fallback", title, source, date])
    return _digest(["payload", article])


def read_snapshot(path):
    path = Path(path)
    if not _BRIEFING.fullmatch(path.name):
        raise ValueError("Not a scheduler briefing")
    before = path.stat()
    raw = path.read_bytes()
    after = path.stat()
    if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise RuntimeError("Briefing changed during read")
    articles = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(articles, list) or any(
        not isinstance(a, dict) or not str(a.get("title") or "").strip() for a in articles
    ):
        raise ValueError("Invalid briefing payload")
    return articles, after.st_mtime_ns, after.st_size


class BriefingPublicationRejected(ValueError):
    """An incomplete scheduler result must not replace the current edition."""


def validate_scheduler_publication(articles, *, size=None):
    """Quality gate for new scheduler editions, not historical/admin edits.

    Count distinct article identities so repeated stories or one huge article
    cannot satisfy the minimum. Invalid configuration fails closed.
    """
    minimum_articles = int(os.environ.get("BRIEFING_PUBLISH_MIN_ARTICLES", "20"))
    minimum_bytes = int(os.environ.get("BRIEFING_PUBLISH_MIN_BYTES", "102400"))
    if minimum_articles < 1 or minimum_bytes < 1:
        raise ValueError("Briefing publication minimums must be positive integers")
    if not isinstance(articles, list) or any(
        not isinstance(a, dict) or not str(a.get("title") or "").strip() for a in articles
    ):
        raise BriefingPublicationRejected("Invalid briefing payload")
    # Match atomic_publish's JSON representation. Also reject non-finite JSON.
    encoded = json.dumps(articles, indent=4, ensure_ascii=False, allow_nan=False).encode("utf-8")
    size = len(encoded) if size is None else size
    distinct = len({article_identity(article) for article in articles})
    if distinct < minimum_articles or size < minimum_bytes:
        raise BriefingPublicationRejected(
            f"{len(articles)} rows / {distinct} distinct stories / {size} bytes; "
            f"requires >= {minimum_articles} distinct stories AND >= {minimum_bytes} bytes"
        )


class IntelligenceStore:
    def __init__(self, path):
        self.path = Path(path)
        self._init_lock = threading.RLock()
        self._initialized = False
        self._read_local = threading.local()

    def _connect(self):
        if sqlite3 is None:
            raise RuntimeError("SQLite is not available in this Python runtime")
        conn = sqlite3.connect(str(self.path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    @contextmanager
    def read_scope(self):
        """One WAL snapshot for a complete synchronous read operation."""
        self.initialize()
        existing = getattr(self._read_local, "connection", None)
        if existing is not None:
            yield existing
            return
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            self._read_local.connection = db
            try:
                yield db
            finally:
                self._read_local.connection = None

    def initialize(self):
        with self._init_lock:
            if self._initialized:
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self._connect()) as db:
                db.execute("PRAGMA journal_mode=WAL")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, 1):
                    raise RuntimeError("Unsupported intelligence schema")
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS articles (
                        share_id TEXT PRIMARY KEY,
                        identity_hash TEXT NOT NULL UNIQUE,
                        created_at INTEGER NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS article_versions (
                        version_id INTEGER PRIMARY KEY,
                        share_id TEXT NOT NULL REFERENCES articles(share_id),
                        payload_hash TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        UNIQUE(share_id, payload_hash)
                    );
                    CREATE TABLE IF NOT EXISTS briefings (
                        filename TEXT PRIMARY KEY,
                        mtime_ns INTEGER NOT NULL,
                        file_size INTEGER NOT NULL,
                        payload_hash TEXT NOT NULL,
                        article_count INTEGER NOT NULL CHECK(article_count >= 0),
                        imported_at INTEGER NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS briefing_latest
                        ON briefings(mtime_ns DESC, filename DESC);
                    CREATE TABLE IF NOT EXISTS briefing_articles (
                        filename TEXT NOT NULL REFERENCES briefings(filename) ON DELETE CASCADE,
                        position INTEGER NOT NULL,
                        version_id INTEGER NOT NULL REFERENCES article_versions(version_id),
                        PRIMARY KEY(filename, position)
                    );
                    CREATE INDEX IF NOT EXISTS briefing_version ON briefing_articles(version_id);
                    CREATE TABLE IF NOT EXISTS intelligence_metadata (
                        key TEXT PRIMARY KEY, value TEXT NOT NULL
                    );
                    PRAGMA user_version=1;
                    COMMIT;
                """)
            self._initialized = True

    def import_file(self, path):
        """Idempotently import one complete snapshot; never edit the source."""
        self.initialize()
        path = Path(path)
        if self.is_authoritative():
            raise RuntimeError("Authoritative store cannot import frozen JSON")
        articles, mtime_ns, size = read_snapshot(path)
        return self._write_snapshot(path.name, articles, mtime_ns, size)

    def _write_snapshot(self, filename, articles, mtime_ns, size, *, cutoff_ns=None):
        if not _BRIEFING.fullmatch(filename):
            raise ValueError("Invalid briefing filename")
        if not isinstance(articles, list) or any(
            not isinstance(a, dict) or not str(a.get("title") or "").strip() for a in articles
        ):
            raise ValueError("Invalid briefing payload")
        # share_id is server-assigned metadata, never part of identity or payload.
        articles = [{k: v for k, v in a.items() if k != "share_id"} for a in articles]
        self.initialize()
        digest = _digest(articles)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT mtime_ns, file_size, payload_hash FROM briefings WHERE filename=?",
                (filename,),
            ).fetchone()
            if old and old["mtime_ns"] > mtime_ns:
                raise RuntimeError("Refusing older revision of existing briefing")
            if old and old["payload_hash"] == digest:
                db.execute("UPDATE briefings SET mtime_ns=?,file_size=? WHERE filename=?",
                           (mtime_ns, size, filename))
                if cutoff_ns is not None:
                    self._prune(db, cutoff_ns)
                return {"filename": filename, "count": len(articles), "changed": False}
            # Revisions of a briefing (including admin remove/restore) replace
            # membership atomically without changing other historical snapshots.
            db.execute("DELETE FROM briefings WHERE filename=?", (filename,))
            db.execute("INSERT INTO briefings VALUES(?,?,?,?,?,?)",
                       (filename, mtime_ns, size, digest, len(articles), int(time.time())))
            for position, article in enumerate(articles):
                identity = article_identity(article)
                row = db.execute("SELECT share_id FROM articles WHERE identity_hash=?",
                                 (identity,)).fetchone()
                if row is None:
                    share_id = uuid.uuid4().hex
                    db.execute("INSERT INTO articles VALUES(?,?,?)",
                               (share_id, identity, int(time.time())))
                else:
                    share_id = row["share_id"]
                payload = _json(article)
                payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                db.execute("""INSERT OR IGNORE INTO article_versions
                           (share_id,payload_hash,payload_json) VALUES(?,?,?)""",
                           (share_id, payload_hash, payload))
                version = db.execute("""SELECT version_id FROM article_versions
                           WHERE share_id=? AND payload_hash=?""",
                           (share_id, payload_hash)).fetchone()["version_id"]
                db.execute("INSERT INTO briefing_articles VALUES(?,?,?)",
                           (filename, position, version))
            if cutoff_ns is not None:
                self._prune(db, cutoff_ns)
            elif old:
                self._remove_orphan_versions(db)
            return {"filename": filename, "count": len(articles), "changed": True}

    def publish_file(self, path, *, cutoff_ns):
        """Commit completed staging JSON and retention in one transaction."""
        articles, mtime_ns, size = read_snapshot(path)
        if not self.is_authoritative():
            raise RuntimeError("Activate intelligence database before publication")
        validate_scheduler_publication(articles, size=size)
        return self._write_snapshot(Path(path).name, articles, mtime_ns, size, cutoff_ns=cutoff_ns)

    def replace_briefing(self, filename, articles):
        """Transactional administrative mutation; never touch a frozen JSON copy."""
        if not self.is_authoritative():
            raise RuntimeError("Activate intelligence database before mutation")
        return self._write_snapshot(filename, articles, time.time_ns(),
                                    len(_json(articles).encode("utf-8")))

    def metadata(self, filename):
        self.initialize()
        with self.read_scope() as db:
            row = db.execute("SELECT * FROM briefings WHERE filename=?", (filename,)).fetchone()
            return dict(row) if row else None

    def latest_metadata(self):
        self.initialize()
        with self.read_scope() as db:
            row = db.execute("""SELECT * FROM briefings WHERE article_count>0
                ORDER BY mtime_ns DESC, filename DESC LIMIT 1""").fetchone()
            return dict(row) if row else None

    def is_authoritative(self):
        if not self.path.is_file():
            return False
        self.initialize()
        with closing(self._connect()) as db:
            return db.execute("SELECT value FROM intelligence_metadata WHERE key='authoritative'").fetchone() is not None

    def activate(self, directory):
        """Offline, explicit cutover gate. Once set, stale JSON cannot re-import."""
        if self.is_authoritative():
            return {"already_authoritative": True}
        report = self.audit(directory)
        if not report["ok"]:
            raise RuntimeError("JSON/SQLite parity audit failed; refusing cutover")
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO intelligence_metadata VALUES('authoritative',?)",
                       (str(time.time_ns()),))
        return report

    def health(self):
        if not self.is_authoritative():
            raise RuntimeError("Intelligence database is not activated")
        with self.read_scope() as db:
            integrity = db.execute("PRAGMA quick_check").fetchone()[0]
            foreign_keys = len(db.execute("PRAGMA foreign_key_check").fetchall())
            rows = db.execute("SELECT COUNT(*),COALESCE(SUM(article_count),0) FROM briefings").fetchone()
            actual = db.execute("SELECT COUNT(*) FROM briefing_articles").fetchone()[0]
            mismatch = db.execute("""SELECT COUNT(*) FROM briefings b WHERE b.article_count <>
                (SELECT COUNT(*) FROM briefing_articles a WHERE a.filename=b.filename)""").fetchone()[0]
            latest = db.execute("SELECT filename FROM briefings WHERE article_count>0 ORDER BY mtime_ns DESC,filename DESC LIMIT 1").fetchone()
        return {"ok": integrity=="ok" and not foreign_keys and rows[1]==actual and not mismatch and bool(latest),
                "integrity": integrity, "foreign_key_errors": foreign_keys,
                "briefings": rows[0], "occurrences": actual, "latest": latest[0] if latest else None,
                "membership_mismatches": mismatch}



    def _remove_orphan_versions(self, db):
        db.execute("""DELETE FROM article_versions WHERE NOT EXISTS
                   (SELECT 1 FROM briefing_articles b WHERE b.version_id=article_versions.version_id)""")
        # Keep only non-content identity tombstones for stable IDs on reappearance.
        # No expired article payload is preserved by these hashes and random IDs.

    def sync_directory(self, directory, *, verify_all=True):
        """Reconcile scheduler files. Offline imports verify all payloads.

        The runtime fast path skips unchanged size/mtime pairs, avoiding a
        full 30-day reparse on every scheduler completion. Offline audit
        always reconstructs and hashes each retained snapshot.
        """
        self.initialize()
        if self.is_authoritative():
            raise RuntimeError("Authoritative store cannot import frozen JSON")
        directory = Path(directory)
        if not directory.is_dir():
            raise FileNotFoundError("Unified history directory missing")
        files = sorted(p for p in directory.glob("briefing_*.json") if p.is_file())
        report = {"files": len(files), "changed": 0, "occurrences": 0, "errors": []}
        known = {}
        if not verify_all:
            with closing(self._connect()) as db:
                known = {row["filename"]: row for row in db.execute(
                    "SELECT filename,mtime_ns,file_size,article_count FROM briefings")}
        for path in files:
            try:
                stat = path.stat()
                row = known.get(path.name)
                if row and (row["mtime_ns"], row["file_size"]) == (stat.st_mtime_ns, stat.st_size):
                    report["occurrences"] += row["article_count"]
                    continue
                result = self.import_file(path)
                report["changed"] += int(result["changed"])
                report["occurrences"] += result["count"]
            except Exception as error:
                report["errors"].append({"filename": path.name, "error": type(error).__name__})
        return report

    def prune_expired(self, cutoff_ns):
        """Prune old briefings and unreferenced payloads; never remove newest nonempty briefing."""
        self.initialize()
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self._prune(db, cutoff_ns)

    def _prune(self, db, cutoff_ns):
        latest = db.execute("""SELECT filename FROM briefings WHERE article_count>0
            ORDER BY mtime_ns DESC,filename DESC LIMIT 1""").fetchone()
        deleted = db.execute("DELETE FROM briefings WHERE mtime_ns<? AND filename<>?",
                             (int(cutoff_ns), latest["filename"] if latest else "")).rowcount
        self._remove_orphan_versions(db)
        return deleted

    def list_briefings(self):
        self.initialize()
        with self.read_scope() as db:
            return [dict(r) for r in db.execute("""SELECT filename,mtime_ns,article_count,
                payload_hash FROM briefings ORDER BY mtime_ns DESC,filename DESC""")]

    def _items(self, db, filename, *, with_ids=True):
        rows = db.execute("""SELECT v.payload_json,v.share_id FROM briefing_articles b
            JOIN article_versions v ON v.version_id=b.version_id
            WHERE b.filename=? ORDER BY b.position""", (filename,))
        return [dict(json.loads(row["payload_json"]), share_id=row["share_id"])
                if with_ids else json.loads(row["payload_json"]) for row in rows]

    def read_briefing(self, filename, *, with_ids=True):
        self.initialize()
        with self.read_scope() as db:
            if not db.execute("SELECT 1 FROM briefings WHERE filename=?", (filename,)).fetchone():
                return None
            return self._items(db, filename, with_ids=with_ids)

    def latest(self):
        self.initialize()
        with self.read_scope() as db:
            row = db.execute("""SELECT filename,mtime_ns,article_count FROM briefings
                WHERE article_count>0 ORDER BY mtime_ns DESC,filename DESC LIMIT 1""").fetchone()
            return dict(row, articles=self._items(db,row["filename"])) if row else None

    def resolve_share_id(self, share_id):
        """Internal storage lookup only; future API must enforce viewer permissions."""
        self.initialize()
        with self.read_scope() as db:
            row = db.execute("""SELECT v.payload_json,v.share_id FROM article_versions v
                JOIN briefing_articles ba ON ba.version_id=v.version_id
                JOIN briefings b ON b.filename=ba.filename
                WHERE v.share_id=? ORDER BY b.mtime_ns DESC,b.filename DESC,ba.position LIMIT 1""",
                (share_id,)).fetchone()
            return dict(json.loads(row["payload_json"]),share_id=row["share_id"]) if row else None

    def export_json(self, directory):
        """Offline rollback export to a new directory, never overwrite history."""
        import os
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=False)
        with self.read_scope():
            for row in self.list_briefings():
                path = directory / row["filename"]
                items = self.read_briefing(row["filename"], with_ids=False)
                with path.open("x", encoding="utf-8") as handle:
                    json.dump(items, handle, ensure_ascii=False, indent=2, allow_nan=False)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.utime(path, ns=(row["mtime_ns"], row["mtime_ns"]))
        return self.audit(directory)

    def audit(self, directory):
        """Verify actual reconstructed content and ordering, not just row counts."""
        self.initialize()
        directory = Path(directory)
        if not directory.is_dir():
            raise FileNotFoundError("Unified history directory missing")
        files = sorted(p for p in directory.glob("briefing_*.json") if p.is_file())
        mismatches = []
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            rows = {r["filename"]: r for r in db.execute("SELECT * FROM briefings")}
            for path in files:
                try:
                    items, mtime, _ = read_snapshot(path)
                    row = rows.pop(path.name, None)
                    if row is None or row["mtime_ns"] != mtime or row["article_count"] != len(items) or (
                        _digest(self._items(db,path.name,with_ids=False)) != _digest(items)
                    ):
                        mismatches.append(path.name)
                except Exception:
                    mismatches.append(path.name)
            extra = sorted(rows)
            counts = {name: db.execute("SELECT COUNT(*) FROM "+name).fetchone()[0]
                      for name in ("briefings","articles","article_versions","briefing_articles")}
            counts["active_articles"] = db.execute(
                "SELECT COUNT(DISTINCT share_id) FROM article_versions").fetchone()[0]
            integrity = db.execute("PRAGMA quick_check").fetchone()[0]
            foreign_keys = len(db.execute("PRAGMA foreign_key_check").fetchall())
        return {"ok": bool(files) and not mismatches and not extra and integrity=="ok" and not foreign_keys,
                "json_files": len(files), "mismatches": mismatches, "extra_db_files": extra,
                "integrity": integrity, "foreign_key_errors": foreign_keys, **counts}
