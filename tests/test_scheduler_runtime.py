import datetime as dt
import json
import tempfile
import threading
import unittest
from pathlib import Path

from news_scrapper.scheduler_runtime import (
    CycleGate, next_deadline, startup_deadline, timestamp, training_digest,
    needs_training, ordered_parallel_map, atomic_publish,
)


class SchedulerRuntimeTests(unittest.TestCase):
    def test_long_cycle_has_no_catchup_run(self):
        started = 1000
        completed = started + 5 * 3600
        self.assertEqual(next_deadline(completed), completed + 4 * 3600)
        self.assertEqual(next_deadline(completed, failed=True), completed + 600)
        self.assertIsNone(next_deadline(completed, enabled=False))

    def test_restart_preserves_completed_deadline(self):
        now = 100000
        due = now + 3600
        state = {"status": "complete", "next_due_at": timestamp(due), "schedule_policy": "completion-v1"}
        self.assertEqual(startup_deadline(now, state, now - 20), due)
        old = {"status": "complete", "completed_at": timestamp(now - 20),
               "next_due_at": timestamp(now + 1)}
        self.assertEqual(startup_deadline(now, old), now - 20 + 14400)
        self.assertEqual(startup_deadline(now, {"status": "running"}, now - 20), now + 120)
        self.assertEqual(startup_deadline(now, {}, now - 3600), now + 10800)
        self.assertEqual(startup_deadline(now, {"status": "failed", "next_due_at": timestamp(now-1)}), now + 5)
        self.assertIsNone(startup_deadline(now, state, enabled=False))

    def test_scan_excludes_training_and_second_scan(self):
        gate = CycleGate()
        stop = threading.Event()
        started = threading.Event()
        entered = threading.Event()
        def train():
            started.set()
            if gate.begin_training(stop):
                entered.set()
                gate.release()
        self.assertTrue(gate.try_scan())
        self.assertFalse(gate.try_scan())
        worker = threading.Thread(target=train)
        worker.start()
        self.assertTrue(started.wait(1))
        self.assertFalse(entered.wait(0.05))
        gate.release()
        self.assertTrue(entered.wait(2))
        worker.join(2)
        self.assertFalse(gate.locked())

    def test_training_excludes_scan_and_shutdown_unblocks_waiter(self):
        gate = CycleGate()
        stop = threading.Event()
        self.assertTrue(gate.begin_training(stop))
        self.assertFalse(gate.try_scan())
        result = []
        worker = threading.Thread(target=lambda: result.append(gate.begin_training(stop)))
        worker.start()
        stop.set()
        worker.join(2)
        self.assertEqual(result, [False])
        gate.release()
        self.assertTrue(gate.try_scan())
        gate.release()

    def test_feedback_digest_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            training = Path(folder) / "training.json"
            model = Path(folder) / "model.pkl"
            training.write_text("[1]", encoding="utf-8")
            old = training_digest(training)
            self.assertTrue(needs_training(training, model, old))
            model.write_bytes(b"model")
            self.assertFalse(needs_training(training, model, old))
            training.write_text("[1,2]", encoding="utf-8")
            self.assertTrue(needs_training(training, model, old))

    def test_parallel_map_is_bounded_and_preserves_order(self):
        lock = threading.Lock()
        barrier = threading.Barrier(3)
        active = peak = 0
        def work(value):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            barrier.wait(timeout=3)
            with lock:
                active -= 1
            return value * 2
        self.assertEqual(ordered_parallel_map(work, range(6), 3), [0,2,4,6,8,10])
        self.assertEqual(peak, 3)

    def test_atomic_publication_retains_previous_report_on_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "briefing.json"
            atomic_publish(path, [{"title": "old"}])
            with self.assertRaises(TypeError):
                atomic_publish(path, [object()])
            self.assertEqual(json.loads(path.read_text()), [{"title": "old"}])
            self.assertEqual(list(Path(folder).iterdir()), [path])
            atomic_publish(path, [{"title": "new"}])
            self.assertEqual(json.loads(path.read_text()), [{"title": "new"}])


if __name__ == "__main__":
    unittest.main()
