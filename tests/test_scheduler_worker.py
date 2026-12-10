"""Small tests of worker preparation and explicit activation gates."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import deployment_role
from news_scrapper.scheduler_worker import validate_settings, legacy_interlock


class WorkerRoleTests(unittest.TestCase):
    def test_default_full_and_worker_guard(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(deployment_role.deployment_role(), "full")
            deployment_role.require_worker_entry()
        with patch.dict("os.environ", {"TECHAXIS_DEPLOYMENT_ROLE": "scheduler_worker"}, clear=True):
            with patch.object(deployment_role, "_worker_entry", False):
                with self.assertRaises(RuntimeError):
                    deployment_role.require_worker_entry()
                deployment_role.authorize_worker_entry()
                deployment_role.require_worker_entry()

    def settings(self, root):
        values = {"TECHAXIS_DEPLOYMENT_ROLE": "scheduler_worker", "TECHAXIS_IDENTITY_MODE": "legacy",
                  "NEWSSCRAPPER_ENV": "production", "UNIFIED_CORPUS_ENABLED": "true",
                  "INTELLIGENCE_SQLITE_AUTHORITATIVE": "true"}
        for key, rel in (("SENSE_MODEL_ROOT", "model_weights"),
                         ("NEWSSCRAPPER_RUNTIME_DIR", "news_scrapper/runtime"),
                         ("VENTURE_LENS_RUNTIME_DIR", "venture_lens/runtime"),
                         ("NEWSSCRAPPER_FRONTEND_DIST", "frontend/dist"),
                         ("KOREAN_TRANSLATION_MODEL_PATH", "model_weights/opus-mt-tc-big-en-ko")):
            values[key] = str(root / rel)
        for key in ("INTELLIGENCE_SQLITE_SHADOW_ENABLED", "FOR_YOU_ENABLED", "FOR_YOU_ADAPTIVE_ENABLED",
                    "TECHAXIS_DIRECTORY_ENABLED", "TECHSCOUT_ACTIVITY_STORE_ENABLED", "JIRA_NEWS_ENABLED",
                    "SCHEDULER_ENABLED", "TECHAXIS_WORKER_CUTOVER_APPROVED"):
            values[key] = "false"
        return values

    def test_preparation_and_activation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            values = self.settings(root)
            validate_settings(root, values)
            with self.assertRaises(RuntimeError):
                validate_settings(root, values, run=True)
            values["SCHEDULER_ENABLED"] = "true"
            with self.assertRaises(RuntimeError):
                validate_settings(root, values)
            with self.assertRaises(RuntimeError):
                validate_settings(root, values, run=True)
            values["TECHAXIS_WORKER_CUTOVER_APPROVED"] = "true"
            validate_settings(root, values, run=True)

    def test_wrong_runtime_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            values = self.settings(root)
            values["NEWSSCRAPPER_RUNTIME_DIR"] = str(root.parent / "wrong")
            with self.assertRaises(RuntimeError):
                validate_settings(root, values)

    def test_legacy_anchor_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "worker"
            anchor = Path(tmp) / "legacy" / "scheduler_owner.lock.oslock"
            with self.assertRaises(FileNotFoundError):
                with legacy_interlock(anchor, root):
                    self.fail("Must not enter")
            self.assertFalse(anchor.exists())

    def test_legacy_lock_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "worker"
            anchor = Path(tmp) / "legacy" / "scheduler_owner.lock.oslock"
            anchor.parent.mkdir()
            anchor.write_bytes(b"0")
            with patch("news_scrapper.scheduler_worker.SchedulerOwnership._try_lock", return_value=False):
                with self.assertRaises(RuntimeError):
                    with legacy_interlock(anchor, root):
                        self.fail("Must not enter")
            self.assertEqual(anchor.read_bytes(), b"0")


if __name__ == "__main__":
    unittest.main()
