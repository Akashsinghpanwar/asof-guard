"""Paired capture uses one callback, query-only scope, and exact ordering."""
import asyncio
import json
from pathlib import Path
import unittest

from asof_guard import (CaptureError, ContractError, Corpus, capture_context_suite,
                        capture_context_suite_async, grade_context_suite, make_query_plan)
from examples.retrieval_demo import retrieve

ROOT=Path(__file__).resolve().parents[1]
RAW=json.loads((ROOT/"examples/corpus.json").read_text())


def candidate(q, *, corrected=True):
    # Controlled counterfactual. The context and scripted response are
    # generated independently and the evaluator never supplies gold labels.
    ids=retrieve(RAW,q,point_in_time=corrected)["source_ids"]
    return {"response":retrieve(RAW,q,point_in_time=True),"context_source_ids":ids}


class ContextCaptureTests(unittest.TestCase):
    def test_complete_independent_context(self):
        corpus=Corpus.from_json(RAW)
        for corrected,total in [(True,36),(False,20)]:
            calls=[]
            def callback(q):
                self.assertEqual(set(q),{"fact","effective_on","known_on"})
                calls.append(q.copy())
                result=candidate(q,corrected=corrected)
                q.clear()
                return result
            obs,ctx=capture_context_suite(corpus,callback)
            report=grade_context_suite(corpus,obs,ctx)
            self.assertEqual(len(calls),36)
            self.assertEqual(report["summary"]["base_passed"],36)
            self.assertEqual(report["summary"]["passed"],total)
            self.assertEqual([r["case_id"] for r in obs["observations"]],
                             [r["case_id"] for r in ctx["contexts"]])

    def test_snapshot_and_explicit_scope(self):
        corpus=Corpus.from_json(RAW)
        plan=make_query_plan(corpus,[c["query"] for c in corpus.query_cases()[::11]])
        shared=[]
        seen=[]
        def callback(q):
            shared[:]=[f"actual-{len(seen)}"]
            seen.append(q)
            return {"response":{"status":"abstain","source_ids":[]},"context_source_ids":shared}
        obs,ctx=capture_context_suite(corpus,callback,query_plan=plan)
        shared.clear()
        self.assertEqual([r["source_ids"] for r in ctx["contexts"]],
                         [[f"actual-{i}"] for i in range(len(seen))])
        report=grade_context_suite(corpus,obs,ctx,query_plan=plan)
        self.assertTrue(report["context_coverage"]["complete"])
        self.assertFalse(report["all_passed"])

    def test_preflight_and_malformed_no_partial(self):
        corpus=Corpus.from_json(RAW)
        calls=[]
        def respond(q):
            calls.append(q)
            return candidate(q)
        with self.assertRaises(ContractError):
            capture_context_suite(corpus,respond,limit=1)
        self.assertFalse(calls)
        bad_answer={"status":"answer","source_ids":[]}
        ok={"status":"abstain","source_ids":[]}
        for data,reason in [
            ({"response":ok},"INVALID_CONTEXT"),
            ({"response":ok,"context_source_ids":["x","x"]},"INVALID_CONTEXT"),
            ({"response":ok,"context_source_ids":"x"},"INVALID_CONTEXT"),
            ({"response":ok,"context_source_ids":[1]},"INVALID_CONTEXT"),
            ({"response":ok,"context_source_ids":[],"gold":1},"INVALID_CONTEXT"),
            ({"response":bad_answer,"context_source_ids":[]},"INVALID_RESPONSE"),
        ]:
            with self.subTest(data=data),self.assertRaises(CaptureError) as cm:
                capture_context_suite(corpus,lambda q:data)
            self.assertEqual(cm.exception.reason,reason)


class AsyncContextCaptureTests(unittest.IsolatedAsyncioTestCase):
    async def test_bounded_out_of_order_pairing(self):
        corpus=Corpus.from_json(RAW)
        active=peak=counter=0
        async def respond(q):
            nonlocal active,peak,counter
            active+=1
            peak=max(peak,active)
            index=counter
            counter+=1
            try:
                await asyncio.sleep(.003 if index%2==0 else 0)
                return candidate(q,corrected=False)
            finally:
                active-=1
        obs,ctx=await capture_context_suite_async(corpus,respond,max_concurrency=3)
        expected=capture_context_suite(corpus,lambda q:candidate(q,corrected=False))
        self.assertEqual((obs,ctx),expected)
        self.assertEqual(peak,3)
        self.assertEqual(counter,36)
        self.assertEqual(active,0)
        self.assertEqual(grade_context_suite(corpus,obs,ctx)["summary"]["passed"],20)

    async def test_invalid_context_cancels_inflight_worker(self):
        corpus=Corpus.from_json(RAW)
        started=asyncio.Event()
        stopped=asyncio.Event()
        calls=[]
        async def callback(q):
            calls.append(q)
            if len(calls)==1:
                await started.wait()
                return {"response":{"status":"abstain","source_ids":[]},"context_source_ids":["x","x"]}
            started.set()
            try:
                await asyncio.sleep(10)
            finally:
                stopped.set()
        with self.assertRaises(CaptureError) as cm:
            await asyncio.wait_for(capture_context_suite_async(corpus,callback,max_concurrency=2),2)
        self.assertEqual(cm.exception.reason,"INVALID_CONTEXT")
        self.assertTrue(stopped.is_set())
        self.assertEqual(len(calls),2)
