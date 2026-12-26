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
