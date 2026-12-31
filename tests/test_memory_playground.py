import json
from pathlib import Path
import re
import unittest

from examples.build_memory_playground import model, render
from examples.agent_memory.replay import replay

ROOT = Path(__file__).resolve().parents[1]


class MemoryPlaygroundTests(unittest.TestCase):
    def test_deterministic_offline_html(self):
        html = render()
        self.assertEqual((ROOT / "docs/memory.html").read_text(), html)
        embedded = re.search(r'<script id="memory-data" type="application/json">(.*?)</script>', html, re.S)
        self.assertEqual(json.loads(embedded.group(1)), model())
        self.assertIn('href="memory.html"', (ROOT / "docs/index.html").read_text())

    def test_all_cases_match_actual_evaluator(self):
        values = model()
        graded = replay()
        self.assertEqual(len(values["cases"]), 8)
        for mode in values["modes"]:
            key = mode["key"]
            self.assertEqual(mode["summary"], graded[key]["summary"])
            for case in values["cases"]:
                expected = next(r for r in graded[key]["cases"] if r["query"] == case["query"])
                row = case["modes"][key]
                self.assertEqual(case["expected"], expected["expected"])
                for field in ("passed", "value_ok", "evidence_ok", "context_knowledge_ok",
                              "future_context_source_ids", "issues"):
                    self.assertEqual(row[field], expected[field])
        # Default scenario: identical value, later cited revision is not eligible.
        case = values["cases"][5]
        self.assertTrue(case["modes"]["latest-only"]["value_ok"])
        self.assertFalse(case["modes"]["latest-only"]["evidence_ok"])
        self.assertTrue(case["modes"]["future-context"]["evidence_ok"])
        self.assertFalse(case["modes"]["future-context"]["context_knowledge_ok"])
