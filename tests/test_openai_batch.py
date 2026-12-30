import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import (Corpus, ContractError, assemble_openai_batch,
                        grade_suite, make_query_plan, openai_batch_plan)
from examples.pep719.replay import capture
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "examples/corpus.json").read_text())


def output(custom_id, observed):
    return {"id": "batch_req_fixture", "custom_id": custom_id, "error": None,
            "response": {"status_code": 200, "request_id": "req_fixture",
                         "body": {"object": "response", "status": "completed",
                                  "error": None, "incomplete_details": None,
                                  "output": [{"type": "reasoning", "summary": []},
                                             {"type": "message", "role": "assistant",
                                              "status": "completed", "content": [
                                                  {"type": "output_text", "text": json.dumps(observed),
                                                   "annotations": []}]}]}}}


class OpenAIBatchTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus.from_json(RAW)
        self.plan = openai_batch_plan(self.corpus, run_id="candidate-a")
        self.rows = [output(c["custom_id"], retrieve(RAW, c["query"], point_in_time=True))
                     for c in reversed(self.plan["cases"])]

    def assemble(self, rows, **kwargs):
        return assemble_openai_batch(self.corpus, map(json.dumps, rows),
                                     run_id="candidate-a", **kwargs)

    def test_no_gold_and_run_bound_ids(self):
        with patch.object(Corpus, "decide", side_effect=AssertionError("oracle used")):
            self.assertEqual(openai_batch_plan(self.corpus, run_id="candidate-a"), self.plan)
            data = self.assemble(self.rows)
        for case in self.plan["cases"]:
            self.assertEqual(set(case), {"case_id", "custom_id", "query"})
            self.assertRegex(case["custom_id"], r"^[a-f0-9]{64}$")
        self.assertEqual(len({c["custom_id"] for c in self.plan["cases"]}), 36)
        self.assertEqual(grade_suite(self.corpus, data, require_complete=True)["summary"]["passed"], 36)
        with self.assertRaisesRegex(ContractError, "unknown custom_id"):
            assemble_openai_batch(self.corpus, map(json.dumps, self.rows), run_id="candidate-b")
        changed = copy.deepcopy(RAW)
        changed[0]["source_id"] += "-changed"
        with self.assertRaisesRegex(ContractError, "unknown custom_id"):
            assemble_openai_batch(Corpus.from_json(changed), map(json.dumps, self.rows), run_id="candidate-a")

    def test_missing_and_duplicates(self):
        report = grade_suite(self.corpus, self.assemble(self.rows[:-1]), require_complete=True)
        self.assertFalse(report["coverage"]["complete"])
        self.assertEqual(report["coverage"]["observed"], 35)
        with self.assertRaisesRegex(ContractError, "duplicate"):
            self.assemble(self.rows + [self.rows[0]])
        self.assertFalse(grade_suite(self.corpus, self.assemble([]), require_complete=True)["coverage"]["complete"])

    def test_failures_are_not_abstentions(self):
        variants = []
        for target, value in [("error", {"code": "batch_expired"}), ("response", None)]:
            variants.append(dict(self.rows[0], **{target: value}))
        for key,value in [("status","incomplete"), ("error", {"code":"failed"}),
                          ("output", [{"type":"function_call"}]), ("output", [])]:
            row = copy.deepcopy(self.rows[0])
            row["response"]["body"][key] = value
            variants.append(row)
        for content in [[{"type":"refusal","refusal":"refused"}],
                        [{"type":"output_text","text":'{"status":"abstain","status":"answer"}'}],
                        [{"type":"output_text","text":"not JSON"}],
                        [{"type":"output_text","text":'{"status":"answer","value":NaN,"source_ids":[]}'}],
                        [{"type":"output_text","text":"{}"},{"type":"output_text","text":"{}"}]]:
            row=copy.deepcopy(self.rows[0])
            row["response"]["body"]["output"][1]["content"]=content
            variants.append(row)
        row=copy.deepcopy(self.rows[0]); row["response"]["status_code"]=429; variants.append(row)
        for row in variants:
            with self.subTest(row=row), self.assertRaisesRegex(ContractError,"OpenAI batch line 2"):
                self.assemble([self.rows[1],row])

    def test_archive_parity_and_custom_scope(self):
        archive=Corpus.from_json(json.loads((ROOT/"examples/pep719/corpus.json").read_text()))
        ids={c["case_id"]: c["custom_id"] for c in openai_batch_plan(archive,run_id="archive")["cases"]}
        for corrected,passes in [(True,132),(False,72)]:
            actual=capture(corrected)
            lines=[json.dumps(output(ids[x["case_id"]],x["response"])) for x in reversed(actual["observations"])]
            converted=assemble_openai_batch(archive,lines,run_id="archive")
            self.assertEqual(converted,actual)
            self.assertEqual(grade_suite(archive,converted,require_complete=True)["summary"]["passed"],passes)
        custom=make_query_plan(self.corpus,[self.plan["cases"][0]["query"]])
        subset=openai_batch_plan(self.corpus,run_id="candidate-a",query_plan=custom)
        self.assertEqual(len(subset["cases"]),1)
        self.assertEqual(len(self.assemble(self.rows[-1:],query_plan=custom)["observations"]),1)
        with self.assertRaisesRegex(ContractError,"unknown custom_id"):
            self.assemble(self.rows,query_plan=custom)

    def test_cli_and_no_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"batch.jsonl"
            cmd=[sys.executable,"-m","asof_guard","openai-batch-import","examples/corpus.json",str(path),"--run-id","candidate-a"]
            plan=subprocess.run([sys.executable,"-m","asof_guard","openai-batch-plan","examples/corpus.json","--run-id","candidate-a"],cwd=ROOT,capture_output=True)
            self.assertEqual(plan.returncode,0,plan.stderr)
            self.assertEqual(json.loads(plan.stdout),self.plan)
            path.write_text("\n".join(map(json.dumps,self.rows))+"\n")
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),self.assemble(self.rows))
            with path.open("a") as stream:
                stream.write(json.dumps(self.rows[0])+"\n")
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,b"")


class BoundOpenAIBatchTests(unittest.TestCase):
    A, B = "a" * 32, "b" * 32

    def test_shuffled_provider_output_and_independent_context(self):
        from asof_guard import assemble_context_batch, grade_context_suite
        for path, count in (("examples/corpus.json", 36), ("examples/pep719/corpus.json", 132)):
            raw = json.loads((ROOT / path).read_text())
            corpus = Corpus.from_json(raw)
            for contaminated, tag in ((False, self.A), (True, self.B)):
                plan = openai_batch_plan(corpus, run_id="replay", capture_id=tag)
                answers, contexts = [], []
                for case in plan["cases"]:
                    q = case["query"]
                    selected = retrieve(raw, q, point_in_time=True)
                    ids = selected["source_ids"]
                    if contaminated:
                        ids = ids + [r["source_id"] for r in raw if r["fact"] == q["fact"]
                                     and r["known_from"] > q["known_on"]]
                    cards = json.loads(json.dumps([r for r in raw if r["source_id"] in ids]))
                    contexts.append({"capture_id": tag, "corpus_sha256": corpus.sha256,
                                     "case_id": case["case_id"],
                                     "source_ids": [card["source_id"] for card in cards]})
                    # Independent scripted response, not derived from the rendered cards.
                    answers.append(output(case["custom_id"], retrieve(raw, q, point_in_time=True)))
                with patch.object(Corpus, "decide", side_effect=AssertionError("oracle used")):
                    obs = assemble_openai_batch(corpus, map(json.dumps, reversed(answers)),
                                                run_id="replay", capture_id=tag)
                    ctx = assemble_context_batch(corpus, map(json.dumps, contexts[1::2]+contexts[::2]),
                                                 capture_id=tag)
                self.assertEqual(obs["capture_id"], tag)
                report = grade_context_suite(corpus, obs, ctx, require_capture_id=True,
                                             require_known_context=True)
                membership = grade_context_suite(corpus, obs, ctx, require_capture_id=True)
                self.assertEqual(membership["summary"]["passed"], count)
                self.assertEqual(report["all_passed"], not contaminated)
                if contaminated:
                    self.assertGreater(sum("FUTURE_CONTEXT_KNOWLEDGE" in r["issues"]
                                           for r in report["results"]), 0)
                    self.assertEqual(fixed["observations"], obs["observations"])
                    with self.assertRaises(ContractError):
                        grade_context_suite(corpus, fixed, ctx, require_capture_id=True)
                else:
                    self.assertEqual(report["summary"]["passed"], count)
                    fixed = obs

    def test_strict_ids_cannot_be_retagged_or_reused_for_smaller_scope(self):
        corpus = Corpus.from_json(RAW)
        def plan(**kw):
            return openai_batch_plan(corpus, run_id="replay", **kw)
        bound = plan(capture_id=self.A)
        self.assertEqual(bound["capture_id"], self.A)
        self.assertNotEqual(bound["cases"][0]["custom_id"], plan()["cases"][0]["custom_id"])
        self.assertNotEqual(bound["cases"][0]["custom_id"], plan(capture_id=self.B)["cases"][0]["custom_id"])
        subset = make_query_plan(corpus, [bound["cases"][0]["query"]])
        self.assertNotEqual(bound["cases"][0]["custom_id"],
                            plan(capture_id=self.A, query_plan=subset)["cases"][0]["custom_id"])
        row = output(bound["cases"][0]["custom_id"], retrieve(RAW, bound["cases"][0]["query"], point_in_time=True))
        legacy_case = plan()["cases"][0]
        legacy = output(legacy_case["custom_id"], retrieve(RAW, legacy_case["query"], point_in_time=True))
        def assemble(rows, **kw):
            return assemble_openai_batch(corpus, map(json.dumps, rows), run_id="replay", **kw)
        for rows, flags in (([row], {}), ([row], {"capture_id": self.B}),
                            ([row], {"capture_id": self.A, "query_plan": subset}),
                            ([legacy], {"capture_id": self.A}),
                            ([row, legacy], {"capture_id": self.A}),
                            ([row, row], {"capture_id": self.A})):
            with self.subTest(flags=flags), self.assertRaises(ContractError):
                assemble(rows, **flags)
        accepted = assemble([row], capture_id=self.A)
        self.assertEqual(len(accepted["observations"]), 1)
        self.assertFalse(grade_suite(corpus, accepted, require_complete=True)["coverage"]["complete"])
        with self.assertRaises(ContractError):
            plan(capture_id="bad")
        with self.assertRaises(ContractError) as error:
            assemble_openai_batch(corpus, ['{"private-name":1,"private-name":2}'],
                                 run_id="replay", capture_id=self.A)
        self.assertNotIn("private-name", str(error.exception))

    def test_cli_bound_roundtrip_and_no_output_on_mismatch(self):
        corpus = Corpus.from_json(RAW)
        common = ["examples/corpus.json", "--run-id", "replay", "--capture-id", self.A]
        p = subprocess.run([sys.executable, "-m", "asof_guard", "openai-batch-plan", *common],
                           cwd=ROOT, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        plan = json.loads(p.stdout)
        self.assertEqual(plan["capture_id"], self.A)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "provider.jsonl"
            path.write_text("\n".join(json.dumps(output(c["custom_id"], retrieve(RAW,c["query"],point_in_time=True)))
                                       for c in plan["cases"]) + "\n")
            cmd = [sys.executable, "-m", "asof_guard", "openai-batch-import", common[0], str(path), *common[1:]]
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["capture_id"], self.A)
            cmd[-1] = self.B
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            self.assertEqual((r.returncode, r.stdout), (2, b""))
            self.assertNotIn(self.B.encode(), r.stderr)
