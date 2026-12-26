import asyncio
import json
from pathlib import Path
import unittest

from asof_guard import CaptureError, ContractError, Corpus, capture_suite, capture_suite_async, grade_suite
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class AsyncCaptureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rows = json.loads((ROOT/"examples/corpus.json").read_text())
        self.corpus=Corpus.from_json(self.rows)

    async def test_full_matrix_bounded_concurrency_and_stable_order(self):
        active=peak=0
        started=0
        barrier=asyncio.Event()
        async def respond(q):
            nonlocal active,peak,started
            self.assertEqual(set(q),{"fact","effective_on","known_on"})
            active+=1
            started+=1
            peak=max(peak,active)
            try:
                if started<=3:
                    if active==3:
                        barrier.set()
                    await barrier.wait()
                await asyncio.sleep(0)
                return retrieve(self.rows,q,point_in_time=True)
            finally:
                active-=1
        result=await asyncio.wait_for(capture_suite_async(self.corpus,respond,max_concurrency=3),5)
        self.assertEqual(peak,3)
        self.assertEqual(started,36)
        self.assertEqual(active,0)
        expected=capture_suite(self.corpus,lambda q:retrieve(self.rows,q,point_in_time=True))
        self.assertEqual(result,expected)
        self.assertEqual(grade_suite(self.corpus,result,require_complete=True)["summary"]["passed"],36)

    async def test_preflight_no_calls(self):
        calls=[]
        async def respond(q):
            calls.append(q)
            return {"status":"abstain","source_ids":[]}
        for kwargs in [{"limit":1},{"max_concurrency":0},{"max_concurrency":True},{"max_concurrency":1.5}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ContractError):
                await capture_suite_async(self.corpus,respond,**kwargs)
        with self.assertRaises(ContractError):
            await capture_suite_async(Corpus([]),respond)
        with self.assertRaises(ContractError):
            await capture_suite_async(self.corpus,None)
        self.assertEqual(calls,[])

    async def test_failure_cancels_inflight_and_stops_new_calls(self):
        started=[]
        both=asyncio.Event()
        cleaned=asyncio.Event()
        async def respond(q):
            started.append(q)
            if len(started)==1:
                await both.wait()
                raise RuntimeError("private failure")
            both.set()
            try:
                await asyncio.Future()
            finally:
                cleaned.set()
        with self.assertRaises(CaptureError) as err:
            await asyncio.wait_for(capture_suite_async(self.corpus,respond,max_concurrency=2),5)
        self.assertEqual(err.exception.reason,"CALL_FAILED")
        self.assertEqual(err.exception.case_id,self.corpus.cases()[0]["case_id"])
        self.assertEqual(len(started),2)
        self.assertTrue(cleaned.is_set())

    async def test_caller_cancellation_cleans_workers(self):
        entered=asyncio.Event()
        cleaned=[]
        async def respond(q):
            entered.set()
            try:
                await asyncio.Future()
            finally:
                cleaned.append(q)
        task=asyncio.create_task(capture_suite_async(self.corpus,respond,max_concurrency=1))
        await asyncio.wait_for(entered.wait(),5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(len(cleaned),1)

    async def test_malformed_stops_and_mutations_isolated(self):
        async def bad(q):
            return {"status":"answer","source_ids":[]}
        with self.assertRaises(CaptureError) as err:
            await capture_suite_async(self.corpus,bad)
        self.assertEqual(err.exception.reason,"INVALID_RESPONSE")
        shared={"status":"answer","value":30,"source_ids":[]}
        i=0
        async def respond(q):
            nonlocal i
            q.clear()
            shared["source_ids"][:]=[f"citation-{i}"]
            i+=1
            return shared
        captured=await capture_suite_async(self.corpus,respond,max_concurrency=4)
        shared["source_ids"].clear()
        self.assertEqual([r["response"]["source_ids"] for r in captured["observations"]],[[f"citation-{i}"] for i in range(36)])
        self.assertTrue(grade_suite(self.corpus,captured,require_complete=True)["coverage"]["complete"])

    async def test_sync_callable_fails_explicitly(self):
        with self.assertRaises(CaptureError) as err:
            await capture_suite_async(self.corpus,lambda q:{"status":"abstain","source_ids":[]})
        self.assertEqual(err.exception.reason,"CALL_FAILED")
