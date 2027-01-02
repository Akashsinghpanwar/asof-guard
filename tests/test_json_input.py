"""Uniform external JSON depth limits without leaking nested property names."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, assemble_batch, assemble_context_batch
from asof_guard import assemble_openai_batch, openai_batch_plan, pending_batch_queries
from asof_guard.csv_import import import_csv
from asof_guard.json_input import bounded_loads, MAX_JSON_DEPTH

ROOT = Path(__file__).resolve().parents[1]
MARK = "PRIVATE_TEST_KEY"
DEEP = ('{"' + MARK + '":') * (MAX_JSON_DEPTH + 1) + "0" + "}" * (MAX_JSON_DEPTH + 1)


class JsonInputTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus.from_json(json.loads((ROOT / "examples/corpus.json").read_text()))

    def test_boundary_and_literal_brackets(self):
        nested = "[" * MAX_JSON_DEPTH + "0" + "]" * MAX_JSON_DEPTH
        self.assertEqual(bounded_loads(nested), json.loads(nested))
        literal = r'\"' + "{[" * 200 + r'\\\"' + "]}" * 200
        good = {"value": literal, "other": ["[" * 200, '"']}
        self.assertEqual(bounded_loads(json.dumps(good)), good)
        for document in (DEEP, "[" + nested + "]", "[" * 12000 + "0" + "]" * 12000):
            with self.subTest(head=document[:2]), self.assertRaisesRegex(ContractError, "nesting exceeds limit"):
                bounded_loads(document)
        for document in ("]", "{", '{"x":"unterminated', '{}{}'):
            with self.subTest(document=document), self.assertRaises(ValueError):
                bounded_loads(document)

    def test_depth_refused_before_duplicate_key_callback(self):
        # Even a duplicate nested property with sensitive text is never
        # passed to a decoder hook on an unsupported-depth document.
        def hook(_pairs):
            self.fail("decoder hook ran on over-deep input")
        with self.assertRaisesRegex(ContractError, "nesting exceeds limit") as result:
            bounded_loads(DEEP, object_pairs_hook=hook)
        self.assertNotIn(MARK, str(result.exception))

    def test_cli_enforces_same_bound_and_no_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deep.json"
            path.write_text(DEEP, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "asof_guard", "suite",
                 "examples/corpus.json", str(path), "--format", "junit"],
                cwd=ROOT, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(result.stdout)
            self.assertIn(b"nesting exceeds limit", result.stderr)
            self.assertNotIn(MARK.encode(), result.stderr)

    def test_batch_and_pending_refuse_deep_outer_rows(self):
        for action in (
            lambda: assemble_batch(self.corpus, [DEEP]),
            lambda: pending_batch_queries(self.corpus, [DEEP]),
            lambda: assemble_context_batch(self.corpus, [DEEP], capture_id="a" * 32),
            lambda: assemble_openai_batch(self.corpus, [DEEP], run_id="run"),
        ):
            with self.subTest(action=action), self.assertRaises(ContractError) as result:
                action()
            self.assertIn("batch line 1", str(result.exception))
            self.assertNotIn(MARK, str(result.exception))

    def test_openai_inner_text_has_its_own_depth_check(self):
        for endpoint in ("responses", "chat-completions"):
            plan = openai_batch_plan(self.corpus, run_id="run", endpoint=endpoint)
            if endpoint == "responses":
                body = {"object": "response", "status": "completed",
                        "output": [{"type": "message", "role": "assistant",
                                    "status": "completed", "content": [
                                        {"type": "output_text", "text": DEEP}]}]}
            else:
                body = {"object": "chat.completion", "choices": [
                    {"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": DEEP}}]}
            row = {"custom_id": plan["cases"][0]["custom_id"],
                   "response": {"status_code": 200, "body": body}}
            with self.subTest(endpoint=endpoint), self.assertRaises(ContractError) as result:
                assemble_openai_batch(self.corpus, [json.dumps(row)], run_id="run", endpoint=endpoint)
            self.assertIn("OpenAI batch line 1", str(result.exception))
            if endpoint == "responses":
                self.assertIn("nesting exceeds limit", str(result.exception))
            self.assertNotIn(MARK, str(result.exception))

    def test_csv_rejects_deep_value_without_key(self):
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["source_id", "fact", "value_json", "effective_from",
                         "effective_to", "known_from", "known_to"])
        writer.writerow(["v1", "f", DEEP, "2026-01-01", "", "2026-01-01", ""])
        stream.seek(0)
        with self.assertRaisesRegex(ContractError, "nesting exceeds limit") as result:
            import_csv(stream)
        self.assertNotIn(MARK, str(result.exception))
