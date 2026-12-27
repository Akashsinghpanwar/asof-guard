"""Test local provider and grader without requiring Node or Promptfoo."""
import copy
import json
import unittest

from examples.promptfoo_demo.assertion import get_assert
from examples.promptfoo_demo.config import config
from examples.promptfoo_demo.provider import call_api


class PromptfooAdapterTests(unittest.TestCase):
    def test_all_queries_drive_independent_provider(self):
        for mode, expected in (("effective-only",(15,27,15)),("as-of",(36,36,36))):
            counts = [0,0,0]
            data = config(mode)
            self.assertEqual(len(data["tests"]),36)
            for test in data["tests"]:
                vars = test["vars"]
                self.assertEqual(set(vars),{"fact","effective_on","known_on","case_id","corpus_sha256"})
                prompt = json.dumps({k:vars[k] for k in ("fact","effective_on","known_on")})
                output = call_api(prompt, data["providers"][0], {"vars":vars})
                self.assertNotIn("error",output)
                result = get_assert(output["output"],{"vars":vars})
                counts[0] += result["pass"]
                counts[1] += result["named_scores"]["value_correct"]
                counts[2] += result["named_scores"]["evidence_correct"]
            self.assertEqual(tuple(counts),expected)

    def test_invalid_output_or_case_id_never_passes(self):
        vars = config("as-of")["tests"][0]["vars"]
        for bad in ("not json",'{"status":"abstain","status":"answer","source_ids":[]}',{},None):
            result = get_assert(bad,{"vars":vars})
            self.assertFalse(result["pass"])
            self.assertEqual(result["score"],0)
        for k in ("case_id","corpus_sha256"):
            result = get_assert('{"status":"abstain","source_ids":[]}',
                                {"vars":{**vars,k:"wrong"}})
            self.assertFalse(result["pass"])

    def test_export_verifier_rejects_missing_and_forged_metrics(self):
        from asof_guard import ContractError
        from examples.promptfoo_demo.verify_export import verify
        mode="as-of"
        data=config(mode)
        results=[]
        for test in data["tests"]:
            vars=test["vars"]
            prompt=json.dumps({k:vars[k] for k in ("fact","effective_on","known_on")})
            response=call_api(prompt,data["providers"][0],{"vars":vars})
            grade=get_assert(response["output"],{"vars":vars})
            results.append({"vars":vars,"provider":{"label":mode},"response":response,
                            "success":grade["pass"],"namedScores":grade["named_scores"]})
        report={"results":{"results":results,"stats":{"errors":0,"successes":36,"failures":0}}}
        self.assertEqual(verify(report,mode)["passed"],36)
        for mutation in ("missing","duplicate","metric","error","outcome"):
            bad=copy.deepcopy(report)
            rows=bad["results"]["results"]
            if mutation=="missing":
                rows.pop()
            elif mutation=="duplicate":
                rows[-1]=rows[0]
            elif mutation=="metric":
                rows[0]["namedScores"]["value_correct"]=0
            elif mutation=="error":
                bad["results"]["stats"]["errors"]=1
            else:
                rows[0]["success"]=False
            with self.subTest(mutation=mutation),self.assertRaises(ContractError):
                verify(bad,mode)
