"""Exercise the portable skill's actual CLI workflow on its own synthetic example."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/asof-guard/SKILL.md"


class AgentSkillTests(unittest.TestCase):
    def test_documented_audit_workflow(self):
        text = SKILL.read_text(encoding="utf-8")
        sample = json.loads(re.search(r"\x60\x60\x60json\s*(.*?)\x60\x60\x60", text, re.S).group(1))
        commands = [line.strip() for line in text.splitlines() if line.strip().startswith("asof-guard ")]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"corpus.json").write_text(json.dumps(sample))
            env = {**os.environ, "PYTHONPATH": str(ROOT)}

            def run(command, code=0, extra=()):
                # Translate documented CLI to the local package's module entry point.
                args, *target = next(c for c in commands if c.startswith(command)).split(" > ")
                argv = args.split()[1:] + list(extra)
                r = subprocess.run([sys.executable, "-m", "asof_guard", *argv],
                                   cwd=d, env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, code, r.stderr)
                if target:
                    (d/target[0]).write_text(r.stdout)
                return r.stdout

            run("asof-guard cases")
            queries = json.loads((d/"queries.json").read_text())
            self.assertNotIn("expected", json.dumps(queries))
            records = []
            for case in queries["cases"]:
                # Toy application sees only the query and its own dated records.
                q = case["query"]
                active = q["effective_on"] >= "2026-01-01" and q["known_on"] >= "2025-12-01"
                if active:
                    version = "old" if q["known_on"] < "2026-03-15" else "corrected"
                    response = {"status":"answer", "value":30, "source_ids":[version]}
                else:
                    response = {"status":"abstain", "source_ids":[]}
                records.append({"corpus_sha256":queries["corpus_sha256"],
                                "case_id":case["case_id"], "response":response})

            def export(rows):
                (d/"responses.jsonl").write_text("\n".join(json.dumps(x) for x in rows)+"\n")

            export(list(reversed(records)))
            run("asof-guard assemble")
            self.assertIn("**Result: PASS**", run("asof-guard suite"))
            export(records[:-1])
            run("asof-guard assemble")
            self.assertIn("**Result: FAIL**", run("asof-guard suite", 1))

            # An actual tagged, serialized context replay with matching answers,
            # then deliberately contaminate context with a future source.
            from asof_guard import Corpus, capture_context_suite
            c = Corpus.from_json(sample)
            answers = {x["case_id"]: x["response"] for x in records}
            by_query = {json.dumps(x["query"], sort_keys=True): x["case_id"] for x in queries["cases"]}

            def callback(q, contaminate=False, obsolete=False):
                ans = answers[by_query[json.dumps(q, sort_keys=True)]]
                cards = [{"source_id":s} for s in ans["source_ids"]]
                if contaminate and q["known_on"] < "2026-03-15":
                    cards.append({"source_id":"corrected"})
                if obsolete and q["effective_on"] >= "2026-01-01" and q["known_on"] >= "2026-03-15":
                    cards.append({"source_id":"old"})
                visible = json.loads(json.dumps(cards))
                return {"response": ans, "context_source_ids":[r["source_id"] for r in visible]}

            old, oldctx = capture_context_suite(c, callback, capture_id="a"*32)
            new, newctx = capture_context_suite(c, lambda q: callback(q, True), capture_id="b"*32)
            for name, obj in (("observations",old),("contexts",oldctx),
                              ("baseline-observations",old),("baseline-contexts",oldctx)):
                (d/(name+".json")).write_text(json.dumps(obj))
            self.assertIn("**Result: PASS**", run("asof-guard context-suite"))
            (d/"observations.json").write_text(json.dumps(new))
            (d/"contexts.json").write_text(json.dumps(newctx))
            self.assertIn("**Result: FAIL**", run("asof-guard context-suite",1))
            self.assertIn("**Result: FAIL**", run("asof-guard compare-context",1))
            (d/"contexts.json").write_text(json.dumps(oldctx))
            self.assertEqual(run("asof-guard context-suite",2),"")
            # The optional v0.6 policy must reject obsolete, already-known
            # same-fact context without changing ordinary known-context checks.
            option = "--require-eligible-fact-context"
            self.assertIn(option, text)
            stale, stalectx = capture_context_suite(c, lambda q: callback(q, obsolete=True), capture_id="c"*32)
            (d/"observations.json").write_text(json.dumps(stale))
            (d/"contexts.json").write_text(json.dumps(stalectx))
            self.assertIn("**Result: PASS**", run("asof-guard context-suite"))
            self.assertIn("**Result: FAIL**", run("asof-guard context-suite",1,extra=(option,)))
