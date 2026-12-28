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
        self.assertIn("git+https://github.com/Akashsinghpanwar/asof-guard.git@", "".join(cells[0]["source"]))
        self.assertTrue(all(c["outputs"]==[] and c["execution_count"] is None for c in cells))
        out=io.StringIO()
        scope={}
        with contextlib.redirect_stdout(out):
            for cell in cells[1:]:
                exec(compile("".join(cell["source"]),cell["id"],"exec"),scope)
        self.assertIn("15/36 -> 36/36",out.getvalue())
        self.assertIn("Baseline:",out.getvalue())
        self.assertTrue(scope["new"]["coverage"]["complete"])
