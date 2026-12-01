"""Best-effort durable cache for scheduler-local BART inference only."""

import hashlib
import json
import os
import re
import time
from pathlib import Path

from news_scrapper.scheduler_runtime import atomic_publish

_KEY = re.compile(r"^[0-9a-f]{64}\.json$")
# Bump when preprocessing or generation semantics change.
CACHE_VERSION = "local-bart-v1"


def model_revision(model_dir):
    """Invalidate cached outputs when the installed local model changes."""
    root = Path(model_dir)
    try:
        entries = []
        for path in sorted(root.rglob("*")):
            if path.is_file():
                stat = path.stat()
                entries.append((path.relative_to(root).as_posix(), stat.st_size, stat.st_mtime_ns))
        if not entries:
            return None
        return hashlib.sha256(json.dumps(entries, ensure_ascii=False).encode("utf-8")).hexdigest()
    except OSError:
        return None


class LocalSummaryCache:
    """Cache successful neural outputs, never exceptions or extractive fallbacks."""

    def __init__(self, directory, revision, max_items=5000, max_age_days=7):
        self.directory = Path(directory)
        self.revision = revision
        self.max_items = max(0, int(max_items))
        self.max_age = max(1, int(max_age_days)) * 86400
        self.hits = 0
        self.writes = 0
        self.errors = 0
        self._count = 0
        if self.enabled:
            self.prune()

    @property
    def enabled(self):
        return bool(self.revision and self.max_items)

    def key(self, kind, text, generation):
        payload = json.dumps([CACHE_VERSION, self.revision, kind, generation, text],
                             ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def prune(self):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            cutoff = time.time() - self.max_age
            entries = []
            for path in self.directory.iterdir():
                if not _KEY.fullmatch(path.name):
                    continue
                try:
                    modified = path.stat().st_mtime
                    if modified < cutoff:
                        path.unlink(missing_ok=True)
                    else:
                        entries.append((modified, path))
                except OSError:
                    self.errors += 1
            entries.sort()
            for _, path in entries[:max(0, len(entries) - self.max_items)]:
                path.unlink(missing_ok=True)
            self._count = min(len(entries), self.max_items)
        except OSError:
            self.errors += 1

    def get(self, kind, text, generation):
        if not self.enabled:
            return None
        path = self.directory / (self.key(kind, text, generation) + ".json")
        try:
            if time.time() - path.stat().st_mtime > self.max_age:
                return None
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, str) and len(value.strip()) >= 10:
                self.hits += 1
                return value
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self.errors += 1
        return None

    def put(self, kind, text, generation, summary):
        if not self.enabled or not isinstance(summary, str) or len(summary.strip()) < 10:
            return
        path = self.directory / (self.key(kind, text, generation) + ".json")
        try:
            existed = path.exists()
            atomic_publish(path, summary)
            self.writes += 1
            if not existed:
                self._count += 1
            if self._count > self.max_items:
                self.prune()
        except OSError:
            self.errors += 1
