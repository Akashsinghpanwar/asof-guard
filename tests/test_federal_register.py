"""Regression for facts from two pairs of official GPO editions."""
import json
import unittest
from examples.federal_register.replay import HERE, make_fixture, replay

class FederalRegisterTests(unittest.TestCase):
    def test_replay_and_coverage(self):
        out=replay(eligible_fact=True)
        for mode, base, known, eligible in (("clean",48,48,48),("latest",24,24,24),
                                             ("future",48,24,24),("stale",48,48,32)):
            with self.subTest(mode=mode):
                self.assertTrue(out[mode]["coverage"])
                self.assertEqual(out[mode]["summary"]["total"],48)
                self.assertEqual(out[mode]["summary"]["base_passed"],base)
                self.assertEqual(out[mode]["summary"]["passed"],known)
                self.assertEqual(out[mode]["eligible_fact_passed"],eligible)
        self.assertEqual(out["latest"]["correct_value_wrong_edition"],14)
        self.assertEqual(out["latest"]["summary"]["value_correct"],38)

    def test_source_manifest_and_reference(self):
        corpus, plan, expected=make_fixture()
        sources=json.loads((HERE/"sources.json").read_text())
        self.assertEqual(len(sources),4)
        self.assertEqual(len(plan["cases"]),len(expected))
        ids={f'{s["document"]}#{name}':(s["published"],value)
             for s in sources for name,value in s["values"].items()}
        self.assertEqual(len(ids),16)
        self.assertEqual(len(corpus.by_id),len(ids))
        for sid,(published,value) in ids.items():
            row=corpus.by_id[sid]
            self.assertEqual(row.value,value)
            self.assertEqual(str(row.known_from),published)
        self.assertTrue(all(len(s["dates_sha256"]) == 64 for s in sources))
