"""Exercise the actual application import branch without loading local models."""
import ast
import builtins
from pathlib import Path
import unittest
from unittest.mock import patch


class WorkerHuntIsolationTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "news_scrapper/application.py"
        self.tree = ast.parse(source.read_text(encoding="utf-8"))
        branches = [node for node in self.tree.body if isinstance(node, ast.If)
                    and isinstance(node.test, ast.Name) and node.test.id == "SCHEDULER_ONLY"
                    and any(isinstance(child, ast.ImportFrom)
                            and child.module == "news_scrapper.discovery_hunt.service"
                            for child in ast.walk(node))]
        self.assertEqual(len(branches), 1)
        self.branch = branches[0]
        self.code = compile(ast.Module(body=[self.branch], type_ignores=[]), str(source), "exec")

    def test_worker_imports_and_calls_without_hunt_package(self):
        with patch.object(builtins, "__import__", side_effect=ModuleNotFoundError("Hunt absent")):
            namespace = {"SCHEDULER_ONLY": True}
            exec(self.code, namespace)
            self.assertIsNone(namespace["record_discovery_hunt"](object(), "story_followed", article_key="x"))

    def test_web_role_keeps_real_hook(self):
        hook = object()
        class Service:
            record_best_effort = hook
        with patch.object(builtins, "__import__", return_value=Service) as importer:
            namespace = {"SCHEDULER_ONLY": False}
            exec(self.code, namespace)
        self.assertIs(namespace["record_discovery_hunt"], hook)
        self.assertEqual(importer.call_args.args[0], "news_scrapper.discovery_hunt.service")

    def test_web_role_does_not_hide_missing_package(self):
        with patch.object(builtins, "__import__", side_effect=ModuleNotFoundError("Hunt absent")):
            with self.assertRaises(ModuleNotFoundError):
                exec(self.code, {"SCHEDULER_ONLY": False})

    def test_no_unconditional_hunt_import_before_role_resolution(self):
        imports = [node for node in self.tree.body if isinstance(node, ast.ImportFrom)
                   and (node.module or "").startswith("news_scrapper.discovery_hunt")]
        self.assertEqual(imports, [])
        guards = [node for node in self.tree.body if isinstance(node, ast.Expr)
                  and isinstance(node.value, ast.Call)
                  and isinstance(node.value.func, ast.Name)
                  and node.value.func.id == "require_worker_entry"]
        self.assertEqual(len(guards), 1)
        self.assertLess(guards[0].lineno, self.branch.lineno)


if __name__ == "__main__":
    unittest.main()
