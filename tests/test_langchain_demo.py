import importlib.util
import json
import unittest
from pathlib import Path

from asof_guard import Corpus, grade_suite
from examples.retrieval_demo import capture as reference_capture


@unittest.skipUnless(importlib.util.find_spec("langchain_core"), "optional LangChain dependency")
class LangChainDemoTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_runnable_outputs_match_reference_and_grade(self):
        from examples.langchain_demo import capture
        rows = json.loads((Path(__file__).resolve().parents[1] / "examples" /
                           "corpus.json").read_text(encoding="utf-8"))
        corpus = Corpus.from_json(rows)
        for point_in_time, expected in (
            (False, {"total": 36, "passed": 15, "value_correct": 27, "evidence_correct": 15}),
            (True, {"total": 36, "passed": 36, "value_correct": 36, "evidence_correct": 36}),
        ):
            with self.subTest(point_in_time=point_in_time):
                observed = await capture(rows, point_in_time=point_in_time)
                self.assertEqual(observed, reference_capture(rows, point_in_time=point_in_time))
                result = grade_suite(corpus, observed, require_complete=True)
                self.assertEqual(result["summary"], expected)
                self.assertTrue(result["coverage"]["complete"])
