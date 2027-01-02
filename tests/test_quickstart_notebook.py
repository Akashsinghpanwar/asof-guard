"""Run all pure-Python quickstart cells without network or Jupyter."""
import contextlib
import io
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class QuickstartNotebookTests(unittest.TestCase):
    def test_notebook_code_and_expected_outputs(self):
        notebook=json.loads((ROOT/"examples/quickstart.ipynb").read_text())
        self.assertEqual(notebook["nbformat"],4)
        cells=[c for c in notebook["cells"] if c["cell_type"]=="code"]
        self.assertEqual(cells[0]["id"],"install")
        self.assertIn("https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.1/asof_guard-0.6.1-py3-none-any.whl#sha256=78aaf6d6434b72d59986fee1dd15eae0ffb67e2d18589d77cfd15cf87762d5db", "".join(cells[0]["source"]))
        self.assertTrue(all(c["outputs"]==[] and c["execution_count"] is None for c in cells))
        out=io.StringIO()
        scope={}
        with contextlib.redirect_stdout(out):
            for cell in cells[1:]:
                exec(compile("".join(cell["source"]),cell["id"],"exec"),scope)
        self.assertIn("15/36 -> 36/36",out.getvalue())
        self.assertIn("Baseline:",out.getvalue())
        self.assertTrue(scope["new"]["coverage"]["complete"])
        self.assertIn("eligible ordinary 8 with context 8",out.getvalue())
        self.assertIn("latest ordinary 8 with context 6",out.getvalue())
        self.assertIn("stripped ordinary 8 with context 5",out.getvalue())
        self.assertEqual(scope["strict_counts"], {"eligible": [8, 8, 8],
                                                "history": [8, 8, 4],
                                                "all": [8, 2, 0]})
