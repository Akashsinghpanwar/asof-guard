import shutil
import tempfile
from pathlib import Path
import unittest

from examples.git_history.replay import replay


@unittest.skipUnless(shutil.which("git"), "Git CLI required for local fixture")
class GitHistoryReplayTests(unittest.TestCase):
    def test_commit_dates_and_unmerged_refs_are_not_publication_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = replay(Path(tmp))
        published = result["published"]
        naive = result["all-ref-dates"]
        leaked = result["leaked-global-context"]
        self.assertEqual(published["summary"]["passed"], 6)
        self.assertEqual(naive["summary"]["value_correct"], 6)
        self.assertEqual(naive["summary"]["passed"], 3)
        self.assertIn("UNKNOWN_CITATION", naive["cases"][2]["issues"])
        for index in (3, 4):
            self.assertIn("FUTURE_KNOWLEDGE", naive["cases"][index]["issues"])
        self.assertEqual(leaked["summary"]["base_passed"], 6)
        self.assertEqual(leaked["summary"]["citations_in_context"], 6)
        self.assertEqual(leaked["summary"]["passed"], 0)
        self.assertIn("UNKNOWN_CONTEXT_SOURCE", leaked["cases"][-1]["issues"])
        self.assertNotIn("FUTURE_CONTEXT_KNOWLEDGE", leaked["cases"][-1]["issues"])
