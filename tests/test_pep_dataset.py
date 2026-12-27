"""Validate the portable PEP archive evaluation files and query-only boundary."""
import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import subprocess
import sys
import unittest

from asof_guard import Corpus, Query, grade_suite
from examples.pep719.export_dataset import render, rows
from examples.pep719.replay import retrieve

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples" / "pep719"


class DatasetTests(unittest.TestCase):
    def test_export_matches_downloadable_files_and_ids(self):
        corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text()))
        query_rows = list(rows("queries"))
        label_rows = list(rows("labels"))
        self.assertEqual(len(query_rows), 132)
        self.assertEqual(len(label_rows), 132)
        self.assertEqual(len({row["case_id"] for row in query_rows}), 132)
        for kind in ("queries", "labels"):
            self.assertEqual((HERE / "dataset" / f"{kind}.jsonl").read_bytes(),
                             render(kind).encode("utf-8"))
        cases = corpus.cases()
        expected_query_fields = {"corpus_sha256", "case_id", "fact", "effective_on", "known_on"}
        expected_label_fields = {"corpus_sha256", "case_id", "expected_status", "expected_reason",
                                 "expected_value", "expected_source_ids"}
        for query, label, case in zip(query_rows, label_rows, cases):
            self.assertEqual(set(query), expected_query_fields)
            self.assertEqual(set(label), expected_label_fields)
            self.assertEqual(query["corpus_sha256"], corpus.sha256)
            self.assertEqual(label["corpus_sha256"], corpus.sha256)
            self.assertEqual(query["case_id"], label["case_id"])
            self.assertEqual(query["case_id"], Query.from_dict({k: query[k] for k in case["query"]}).case_id)
            self.assertEqual({k: label[f"expected_{k}"] for k in case["expected"]}, case["expected"])

    def test_query_file_can_drive_actual_retrieval_without_labels(self):
        query_rows = [json.loads(line) for line in (HERE / "dataset/queries.jsonl").read_text().splitlines()]
        corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text()))
        snapshots = json.loads((HERE / "snapshots.json").read_text())
        for as_of, expected in ((False, (96, 72, 72)), (True, (132, 132, 132))):
            observations = []
            for row in query_rows:
                query = {k: row[k] for k in ("fact", "effective_on", "known_on")}
                observations.append({"case_id": row["case_id"], "query": query,
                                     "response": retrieve(snapshots, query, as_of=as_of)})
            report = grade_suite(corpus, {"corpus_sha256": corpus.sha256, "observations": observations},
                                 require_complete=True)
            self.assertTrue(report["coverage"]["complete"])
            self.assertEqual(tuple(report["summary"][k] for k in
                                   ("value_correct", "evidence_correct", "passed")), expected)

    def test_cli_outputs_exact_jsonl(self):
        for kind in ("queries", "labels"):
            actual = subprocess.check_output([sys.executable, "-m",
                                              "examples.pep719.export_dataset", "--kind", kind],
                                             cwd=ROOT)
            self.assertEqual(actual, (HERE / "dataset" / f"{kind}.jsonl").read_bytes())

    def test_invalid_kind(self):
        with self.assertRaises(ValueError):
            list(rows("incorrect"))

try:
    DATASETS_SUPPORTED = version("datasets") == "5.2.0"
except PackageNotFoundError:
    DATASETS_SUPPORTED = False


@unittest.skipUnless(DATASETS_SUPPORTED, "optional loader test requires datasets==5.2.0")
class HuggingFaceDatasetTests(unittest.TestCase):
    def test_local_datasets_round_trip_preserves_exact_rows(self):
        from datasets import Dataset
        for kind in ("queries", "labels"):
            raw = [json.loads(line) for line in
                   (HERE / "dataset" / f"{kind}.jsonl").read_text().splitlines()]
            dataset = Dataset.from_list(raw)
            self.assertEqual(len(dataset), 132)
            self.assertEqual(dataset.to_list(), raw)
            if kind == "queries":
                for row in dataset:
                    query = {k: row[k] for k in ("fact", "effective_on", "known_on")}
                    self.assertEqual(Query.from_dict(query).case_id, row["case_id"])

    def test_hugging_face_parquet_loader_preserves_case_ids(self):
        from datasets import Dataset
        for kind in ("queries", "labels"):
            local = Dataset.from_parquet(str(HERE / "dataset" / f"{kind}.parquet"))
            self.assertEqual(local.to_list(), list(rows(kind)))
            if kind == "queries":
                for row in local:
                    self.assertEqual(Query.from_dict({k:row[k] for k in
                        ("fact", "effective_on", "known_on")}).case_id, row["case_id"])


try:
    import pyarrow
    PARQUET_SUPPORTED = True
except ImportError:
    PARQUET_SUPPORTED = False


@unittest.skipUnless(PARQUET_SUPPORTED, "optional Parquet test requires pyarrow")
class TypedParquetTests(unittest.TestCase):
    def test_packaged_parquet_values_and_schema_match_jsonl(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from examples.pep719.export_parquet import table
        for kind in ("queries", "labels"):
            shipped = pq.read_table(HERE / "dataset" / f"{kind}.parquet")
            self.assertEqual(shipped.schema, table(kind).schema)
            self.assertEqual(shipped.to_pylist(), list(rows(kind)))
            if kind == "queries":
                self.assertEqual(shipped.schema.field("known_on").type, pa.string())
                self.assertEqual(shipped.schema.field("effective_on").type, pa.string())
                for row in shipped.to_pylist():
                    self.assertEqual(Query.from_dict({k:row[k] for k in
                        ("fact", "effective_on", "known_on")}).case_id, row["case_id"])

    def test_export_refuses_to_overwrite(self):
        import tempfile
        import pyarrow.parquet as pq
        from examples.pep719.export_parquet import write
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "queries.parquet"
            write("queries", output)
            original = output.read_bytes()
            self.assertEqual(pq.read_table(output).to_pylist(), list(rows("queries")))
            with self.assertRaises(FileExistsError):
                write("labels", output)
            self.assertEqual(output.read_bytes(), original)
