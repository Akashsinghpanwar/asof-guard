"""CSV ingestion must preserve the canonical evidence contract."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import ContractError, Corpus
from asof_guard.csv_import import import_csv

ROOT = Path(__file__).resolve().parents[1]
HEADER = "source_id,fact,value_json,effective_from,effective_to,known_from,known_to\n"
ROW = "v1,f,30,2026-01-01,,2026-01-10,\n"


class CSVImportTests(unittest.TestCase):
    def test_existing_fixture_same_digest(self):
        original = Corpus.from_json(json.loads((ROOT / "examples/corpus.json").read_text()))
        with (ROOT / "examples/corpus.csv").open(newline="", encoding="utf-8") as stream:
            imported = import_csv(stream)
        self.assertEqual(original.sha256, imported.sha256)
        self.assertEqual(original.cases(), imported.cases())

    def test_json_scalars_and_quoted_values(self):
        values = [True, 1, 1.0, -0.0, 10**40, "1", "", "東京, \"quoted\"\nline"]
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(HEADER.strip().split(","))
        for i, value in enumerate(values):
            writer.writerow([f"v{i}", "f", json.dumps(value, ensure_ascii=False),
                             "2026-01-01", "", "2026-01-10", ""])
        corpus = import_csv(io.StringIO(stream.getvalue(), newline=""))
        for expected, record in zip(values, corpus.records):
            self.assertEqual(json.dumps(expected), json.dumps(record.value))
            self.assertIsNone(record.effective_to)
            self.assertIsNone(record.known_to)

    def test_invalid_data_is_not_silently_repaired(self):
        bad_inputs = ["", HEADER, HEADER + ROW + ROW,
                      HEADER.replace("known_to", "source_id") + ROW,
                      HEADER + ROW.rstrip("\n") + ",extra\n",
                      HEADER + "v1,f,30,2026-01-01,,2026-01-10\n",
                      HEADER + ROW.replace("30", "null"),
                      HEADER + ROW.replace("30", "NaN"),
                      HEADER + ROW.replace("30", "1e999"),
                      HEADER + ROW.replace("30", ""),
                      HEADER + ROW.replace("30", "[]"),
                      HEADER + ROW.replace("2026-01-10", "01/10/2026"),
                      HEADER + ROW.replace("2026-01-01,", "2026-01-01,2025-01-01"),
                      HEADER + ROW.replace("30", '"unterminated')]
        for content in bad_inputs:
            with self.subTest(content=content):
                with self.assertRaises(ContractError):
                    import_csv(io.StringIO(content))

    def test_cli_bom_and_failure_without_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.csv"
            path.write_text(HEADER + ROW, encoding="utf-8-sig")
            cmd = [sys.executable, "-m", "asof_guard", "import-csv", str(path)]
            output = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            self.assertEqual(output.returncode, 0, output.stderr)
            self.assertEqual(json.loads(output.stdout)[0]["value"], 30)
            path.write_text(HEADER + ROW + "broken\n")
            output = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            self.assertEqual(output.returncode, 2)
            self.assertEqual(output.stdout, b"")
