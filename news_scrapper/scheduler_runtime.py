"""Small, dependency-free primitives for the single-owner scheduler."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from contextlib import contextmanager
from pathlib import Path


class CycleGate:
    """Mutual exclusion of full scheduled cycles and model retraining."""

    def __init__(self):
        self._lock = threading.Lock()

    def try_scan(self):
        return self._lock.acquire(blocking=False)

    def begin_training(self, stop_event):
        while not stop_event.is_set():
            if self._lock.acquire(timeout=0.5):
                if stop_event.is_set():
                    self._lock.release()
                    return False
                return True
        return False

    def release(self):
        self._lock.release()

    def locked(self):
        return self._lock.locked()


def next_deadline(completed, *, enabled=True, failed=False, retry_seconds=600, interval_seconds=14400):
    if not enabled:
        return None
    return completed + (retry_seconds if failed else interval_seconds)


def startup_deadline(now, state, latest_mtime=None, *, enabled=True, interval_seconds=14400):
    """Restore the real completion-based deadline after an application restart."""
    if not enabled:
        return None
    if state.get("status") in {"running", "stopped", "queued"}:
        return now + 120
    if state.get("status") in {"complete", "failed", "deferred"}:
        try:
            if state.get("status") == "complete" and state.get("schedule_policy") != "completion-v1":
                completed = dt.datetime.fromisoformat(str(state.get("completed_at") or ""))
                if completed.tzinfo is not None:
                    return max(now + 5, completed.timestamp() + interval_seconds)
            due = dt.datetime.fromisoformat(str(state.get("next_due_at") or ""))
            if due.tzinfo is not None:
                return max(now + 5, due.timestamp())
        except (ValueError, TypeError, OverflowError):
            pass
    return max(now + 5, latest_mtime + interval_seconds) if latest_mtime is not None else now + 120


def timestamp(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat(timespec="seconds") if epoch is not None else None


def format_scheduler_ist(epoch):
    """Presentation only: keep persisted timestamps and deadlines in UTC."""
    if epoch is None:
        return "Not scheduled"
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    return dt.datetime.fromtimestamp(epoch, ist).strftime("%d %b %Y, %I:%M:%S %p IST")


def training_digest(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except FileNotFoundError:
        return ""


def needs_training(training_path, model_path, applied_digest):
    digest = training_digest(training_path)
    if not digest:
        return False
    model = Path(model_path)
    if not model.exists():
        return True
    if applied_digest:
        return applied_digest != digest
    return Path(training_path).stat().st_mtime_ns > model.stat().st_mtime_ns


def ordered_parallel_map(fn, items, workers=1):
    """Bound simultaneous independent I/O; preserve input order."""
    workers = max(1, min(4, int(workers)))
    if workers == 1:
        return [fn(item) for item in items]
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="scheduler_io") as pool:
        return list(pool.map(fn, items))


@contextmanager
def ordered_prefetch(fn, items, workers=1):
    """Bound outstanding local I/O while a consumer handles each ordered result.

    Unlike an eager map, the first completed ordered result is available
    immediately and later work proceeds while the consumer is busy.
    The context joins running tasks and cancels queued tasks on every exit.
    """
    workers = max(1, min(4, int(workers)))
    source = iter(items)
    if workers == 1:
        yield map(fn, source)
        return
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="scheduler_prefetch")
    pending = deque()

    def submit_one():
        try:
            item = next(source)
        except StopIteration:
            return
        pending.append(pool.submit(fn, item))

    def consume():
        while pending:
            future = pending.popleft()
            result = future.result()
            submit_one()
            yield result

    try:
        for _ in range(workers * 2):
            submit_one()
        yield consume()
    finally:
        for future in pending:
            future.cancel()
        pool.shutdown(wait=True, cancel_futures=True)


def atomic_publish(path, payload):
    """Never expose a partially serialized briefing to archive readers."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=4, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
