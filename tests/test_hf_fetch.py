"""Pinned public fixture download checks without using the network in CI."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from examples.pep719 import fetch_hf as hf

HERE = Path(__file__).resolve().parents[1] / "examples/pep719"

def source(name):
    return (HERE / (name if name == "corpus.json" else "dataset/" + name)).read_bytes()


class HFDownloadTests(unittest.TestCase):
    def test_pinned_bytes_and_separate_folders(self):
        for filename, (n, h) in hf.FILES.items():
            b = source(filename)
            self.assertEqual((len(b), hashlib.sha256(b).hexdigest()), (n, h))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def fake(url, timeout):
                self.assertEqual(timeout, 30)
                self.assertTrue(url.startswith(hf.BASE))
                return io.BytesIO(source(url.rsplit("/", 1)[-1]))
            with patch.object(hf, "urlopen", side_effect=fake):
                query, evaluator = root/"query", root/"evaluator"
                self.assertEqual(hf.download(query), list(hf.KINDS["queries"]))
                self.assertEqual(hf.download(evaluator, "evaluator"), list(hf.KINDS["evaluator"]))
                self.assertEqual({p.name for p in query.iterdir()}, set(hf.KINDS["queries"]))
                self.assertEqual({p.name for p in evaluator.iterdir()}, set(hf.KINDS["evaluator"]))
                for kind, folder in (("queries",query), ("evaluator",evaluator)):
                    for name in hf.KINDS[kind]:
                        self.assertEqual((folder/name).read_bytes(), source(name))
                with self.assertRaisesRegex(ValueError, "new output"):
                    hf.download(query)

    def test_refuses_malformed_second_file_without_partial_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/"download"
            for payload in (b"", source("queries.parquet")+b"x", b"x"*hf.FILES["queries.parquet"][0]):
                with self.subTest(size=len(payload)), patch.object(hf, "urlopen",
                        side_effect=[io.BytesIO(source("queries.jsonl")), io.BytesIO(payload)]):
                    with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
                        hf.download(root)
                    self.assertFalse(root.exists())
            with patch.object(hf, "urlopen", side_effect=[io.BytesIO(source("queries.jsonl")), OSError("offline")]):
                with self.assertRaises(OSError):
                    hf.download(root)
                self.assertFalse(root.exists())
