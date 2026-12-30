import json
from pathlib import Path
import re
import unittest

from examples.build_playground import model, render

ROOT = Path(__file__).resolve().parents[1]


class PlaygroundTests(unittest.TestCase):
    def test_committed_html_is_reproducible(self):
        self.assertEqual((ROOT/"docs/index.html").read_text(), render())

    def test_embedded_result_is_actual_python_model(self):
        match=re.search(r'<script type="application/json" id="fixture-data">(.*?)</script>',render(),re.S)
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match.group(1)),model())

    def test_both_datasets_and_representative_cases(self):
        refund, pep=model()["datasets"]
        self.assertEqual((refund["before"]["total"],refund["hidden"],refund["after"]["passed"]),(36,12,36))
        self.assertEqual((pep["before"]["total"],pep["hidden"],pep["after"]["passed"]),(132,24,132))
        for dataset in (refund,pep):
            self.assertEqual(len(dataset["cases"]),4)
            case=dataset["cases"][0]
            self.assertTrue(case["baseline"]["grade"]["value_ok"])
            self.assertFalse(case["baseline"]["grade"]["evidence_ok"])
            self.assertTrue(case["fixed"]["grade"]["passed"])

    def test_context_metrics_and_counterfactual(self):
        for d,total,latest in zip(model()["datasets"],(36,132),(20,84)):
            metrics=d["context_metrics"]
            self.assertEqual(metrics["eligible"]["base_passed"],total)
            self.assertEqual(metrics["latest"]["base_passed"],total)
            self.assertEqual(metrics["eligible"]["passed"],total)
            self.assertEqual(metrics["latest"]["passed"],latest)
            c=d["cases"][0]
            self.assertTrue(c["fixed"]["grade"]["passed"])
            self.assertTrue(c["contexts"]["eligible"]["passed"])
            self.assertFalse(c["contexts"]["latest"]["passed"])
            self.assertEqual(c["contexts"]["latest"]["issues"],["CITATION_NOT_IN_CONTEXT"])
            self.assertEqual(c["contexts"]["eligible"]["source_ids"],c["fixed"]["response"]["source_ids"])

    def test_future_context_keeps_all_citations_visible_but_strict_gate_fails(self):
        for d,total,strict_passes in zip(model()["datasets"],(36,132),(6,24)):
            metrics=d["context_metrics"]
            self.assertEqual(metrics["eligible"]["strict_passed"],total)
            self.assertEqual(metrics["future"]["base_passed"],total)
            self.assertEqual(metrics["future"]["citations_in_context"],total)
            self.assertEqual(metrics["future"]["passed"],total)
            self.assertEqual(metrics["future"]["strict_passed"],strict_passes)
            self.assertEqual(metrics["future"]["known_context_passed"],strict_passes)
            first=d["cases"][0]
            result=first["contexts"]["future"]
            self.assertTrue(result["passed"])
            self.assertTrue(result["citations_in_context"])
            self.assertFalse(result["strict_passed"])
            self.assertFalse(result["context_knowledge_ok"])
            self.assertEqual(result["strict_issues"],["FUTURE_CONTEXT_KNOWLEDGE"])
            self.assertTrue(set(result["future_source_ids"]).issubset(result["source_ids"]))
            self.assertTrue(set(first["fixed"]["response"]["source_ids"]).issubset(result["source_ids"]))
            self.assertFalse(set(first["fixed"]["response"]["source_ids"]) & set(result["future_source_ids"]))
