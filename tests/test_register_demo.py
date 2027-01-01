"""Check public-notice demo bytes and real grader results at each UI state."""
import json
from pathlib import Path
import re
import unittest
from examples.federal_register.build_demo import model, render, TARGET
from examples.federal_register.replay import replay

class RegisterDemoTests(unittest.TestCase):
    def test_generated_bytes(self):
        self.assertEqual(TARGET.read_text(encoding="utf-8"),render())
        raw=re.search(r'<script id="register-data" type="application/json">(.*?)</script>',
                      TARGET.read_text(encoding="utf-8"),re.S).group(1)
        self.assertEqual(json.loads(raw),model())

    def test_all_summaries_and_states(self):
        data=model()
        totals=replay(eligible_fact=True)
        self.assertEqual(len(data["cases"]),48)
        self.assertEqual(len(data["sources"]),4)
        for k, reports in data["summaries"].items():
            with self.subTest(mode=k):
                self.assertEqual(reports["known"],totals[k]["summary"])
                self.assertEqual(reports["eligible"]["passed"],totals[k]["eligible_fact_passed"])
                for c in data["cases"]:
                    r=c["modes"][k]
                    self.assertEqual(r["known_passed"],r["value_ok"] and r["evidence_ok"] and r["knowledge_ok"])
                    self.assertEqual(r["eligible_passed"],r["known_passed"] and r["eligible_ok"])
                    for sid in r["context"]+r["response"]["source_ids"]:
                        self.assertIn(sid.split("#")[0],{s["document"] for s in data["sources"]})
