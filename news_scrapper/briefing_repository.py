"""Explicit storage boundary; path names are logical briefing keys in DB mode."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
from .intelligence_store import _BRIEFING


class BriefingRepository:
    def __init__(self, store, history_dir, *, authoritative=False):
        self.store = store
        self.history = Path(history_dir).resolve()
        self.authoritative = authoritative

    def owns(self, path):
        p = Path(path)
        return (self.authoritative and p.parent.resolve() == self.history
                and bool(_BRIEFING.fullmatch(p.name)))

    def read_scope(self):
        return self.store.read_scope() if self.authoritative else nullcontext()

    def files(self):
        # Preserve all scheduler snapshots in their DB order; leave manual
        # history on disk, and never expose frozen scheduler JSON as fallback.
        return sorted(str(self.history / row["filename"]) for row in self.store.list_briefings())

    def latest(self):
        row = self.store.latest_metadata()
        return str(self.history / row["filename"]) if row else None

    def read(self, path):
        if self.owns(path):
            rows = self.store.read_briefing(Path(path).name)
            if rows is None:
                raise FileNotFoundError(str(path))
            return rows
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def exists(self, path):
        if self.owns(path):
            return self.store.metadata(Path(path).name) is not None
        return os.path.exists(path)

    def signatures(self, paths):
        rows = {r["filename"]: r for r in self.store.list_briefings()} if self.authoritative else {}
        out = {}
        for path in paths:
            name = str(path)
            if self.owns(path):
                row = rows.get(Path(path).name)
                if row is None:
                    raise FileNotFoundError(name)
                out[name] = (row["mtime_ns"], row["payload_hash"])
            else:
                st = os.stat(path)
                out[name] = (st.st_mtime_ns, st.st_size)
        return out

    def mtime(self, path):
        if self.owns(path):
            row = self.store.metadata(Path(path).name)
            if row is None:
                raise FileNotFoundError(str(path))
            return row["mtime_ns"] / 1e9
        return os.path.getmtime(path)
