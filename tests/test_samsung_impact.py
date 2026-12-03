"""Regression coverage for the Samsung-wide dossier insight contract."""
import ast
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from news_scrapper.adapters import samsung_chat


class SamsungImpactTests(unittest.TestCase):
    def test_chat_generates_insight_in_same_request(self):
        impact = (
            "For Samsung's mobile and semiconductor businesses, more efficient "
            "inference could affect device performance and customer demand for "
            "processing hardware. Samsung could benchmark the approach against "
            "its existing product requirements before considering adoption. "
            "The article does not establish an internal Samsung decision, so "
            "the business opportunity depends on real-world performance, "
            "integration costs and competing alternatives."
        )
        payload = {
            "title": "Efficient inference",
            "summary_lead": "A vendor announced a new inference approach.",
            "key_points": ["The approach reduces inference compute requirements."],
            "why_it_matters": impact,
        }
        with patch.object(samsung_chat, "call_samsung_chat", return_value={
            "content": json.dumps(payload)
        }) as call:
            result = samsung_chat.summarize_article_with_chat({
                "title": "Efficient inference", "full_contents": "Article evidence."
            })
        call.assert_called_once()
        prompt = call.call_args.args[0]
        self.assertIn("60-90 word paragraph", prompt)
        self.assertIn("enterprise-wide Samsung perspective", prompt)
        self.assertIn("Article evidence.", prompt)
        self.assertEqual(result["why_it_matters"], impact)
        self.assertEqual(result["why_matters"], impact)
        self.assertEqual(result["chat_summary_status"], "success")

    def test_deterministic_fallback_is_samsung_specific_and_qualified(self):
        # Extract only the pure fallback function; importing the application
        # would initialize the entire server and local model environment.
        source = Path(__file__).resolve().parents[1] / "news_scrapper" / "application.py"
        module = ast.parse(source.read_text(encoding="utf-8"))
        function = next(node for node in module.body if isinstance(node, ast.FunctionDef)
                        and node.name == "fallback_why_it_matters")
        namespace = {"re": re}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
        fallback = namespace[function.name]
        for category in ("AI", "Broadcast", "Semiconductor", "Mobile Devices", "Other"):
            with self.subTest(category=category):
                result = fallback({"category": category, "source_count": 2})
                self.assertIn("Samsung", result)
                self.assertIn("category-level assessment", result)
                self.assertIn("2 sources", result)
                self.assertGreaterEqual(len(result.split()), 45)


if __name__ == "__main__":
    unittest.main()
