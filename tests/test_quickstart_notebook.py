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
        self.assertIn("https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee", "".join(cells[0]["source"]))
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
