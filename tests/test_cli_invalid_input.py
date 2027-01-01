"""Malformed deep JSON must not be mistaken for a scored test failure."""
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import ContractError
from asof_guard.csv_import import import_csv

ROOT = Path(__file__).resolve().parents[1]
# CPython parser limits vary by version. This is invalid for our shallow
# contract even on interpreters that successfully parse it.
DEEP = "[" * 12000 + "0" + "]" * 12000
CSV = ("source_id,fact,value_json,effective_from,effective_to,known_from,known_to\n"
       "v1,f," + DEEP + ",2026-01-01,,2026-01-01,\n")


class InvalidInputTests(unittest.TestCase):
    def test_cli_invalid_json_exit_two_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "deep.json"
            corpus = ROOT / "examples/corpus.json"
            query = ROOT / "examples/query.json"
            # Cover both container types. Include a sentinel key in the
            # nested-object case to confirm the depth error doesn't echo it.
            for raw in (DEEP, '{"PRIVATE_TEST_KEY":' * 12000 + "0" + "}" * 12000):
                data.write_text(raw, encoding="utf-8")
                for command in (
                    ["cases", str(data)],
                    ["check", str(corpus), str(query), str(data)],
                    ["import-snapshots", str(data)],
                    ["suite", str(corpus), str(data), "--require-complete", "--format", "markdown"],
                ):
                    with self.subTest(command=command[0], container=raw[0]):
                        result = subprocess.run([sys.executable, "-m", "asof_guard", *command],
                                                cwd=ROOT, capture_output=True, timeout=20)
                        self.assertEqual(result.returncode, 2, result.stderr)
                        self.assertEqual(result.stdout, b"")
                        self.assertNotIn(b"Traceback", result.stderr)
                        self.assertNotIn(b"PRIVATE_TEST_KEY", result.stderr)
                        self.assertIn(b"asof-guard:", result.stderr)

    def test_csv_over_nested_value_contract_and_cli_exit_two(self):
        with self.assertRaises(ContractError):
            import_csv(io.StringIO(CSV))
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "deep.csv"
            data.write_text(CSV, encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "asof_guard", "import-csv", str(data)],
                                    cwd=ROOT, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertIn(b"asof-guard:", result.stderr)
