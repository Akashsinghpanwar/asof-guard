"""Frozen-cutoff audits catch trusted-manifest history rewrites."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, audit_history
from examples.pep719.history_audit import audit_archive

ROOT = Path(__file__).resolve().parents[1]


class HistoryAuditTests(unittest.TestCase):
    def setUp(self):
        p = ROOT / "examples/delta"
        self.old = json.loads((p / "before.json").read_text())
        self.new = json.loads((p / "after.json").read_text())
        self.previous = Corpus.from_json(self.old)
        self.retained = [*self.new, self.old[1]]

    def test_later_correction_preserves_prior_decisions(self):
        report = audit_history(self.previous, Corpus.from_json(self.retained),
                               known_through="2026-03-14")
        self.assertTrue(report["history_preserved"])
        self.assertEqual(report["queries_checked"], 6)
        self.assertEqual(report["changes"], [])
        # Including the new publication day changes the selected citation,
        # although the actual answer value is unchanged.
        extended = audit_history(self.previous, Corpus.from_json(self.retained),
                                 known_through="2026-03-15")
        self.assertFalse(extended["history_preserved"])
        self.assertTrue(all(x["changed_fields"] == ["source_ids"] for x in extended["changes"]))

    def test_deleted_record_and_same_id_rewrite(self):
        report = audit_history(self.previous, Corpus.from_json(self.new), known_through="2026-03-14")
        self.assertEqual(report["changed_decisions"], 2)
        self.assertEqual({r["query"]["fact"] for r in report["changes"]}, {"notice_days"})
        modified = [{**r,"value":31} if r["source_id"] == "refund-old" else r
                    for r in self.retained]
        report = audit_history(self.previous, Corpus.from_json(modified), known_through="2026-03-14")
        self.assertEqual(report["changed_decisions"], 2)
        self.assertTrue(all(r["changed_fields"] == ["value"] for r in report["changes"]))
        self.assertIn("2026-03-14", {r["query"]["known_on"] for r in report["changes"]})

    def test_limit_no_changes_and_invalid_cutoff(self):
        same = audit_history(self.previous, self.previous, known_through="2026-03-14")
        self.assertEqual(same["queries_checked"],0)
        self.assertTrue(same["history_preserved"])
        with self.assertRaises(ContractError):
            audit_history(self.previous, Corpus.from_json(self.new), known_through="2026-03-14", limit=3)
        with self.assertRaises(ContractError):
            audit_history(self.previous, self.previous, known_through="invalid")

    def test_real_archive_prefixes(self):
        rows = json.loads((ROOT/"examples/pep719/corpus.json").read_text())
        report = audit_archive(rows)
        self.assertEqual([(x["queries_checked"],x["changed_decisions"])
                          for x in report["archive_prefixes"]], [(36,0),(60,0),(84,0),(108,0)])
        self.assertEqual(report["latest_only_manifest"]["changed_decisions"],48)
        self.assertFalse(report["latest_only_manifest"]["history_preserved"])

    def test_cli_fail_and_unchanged(self):
        base = [sys.executable, "-m", "asof_guard", "audit-history",
                "examples/delta/before.json"]
        for path, code in [("examples/delta/after.json",1),("examples/delta/before.json",0)]:
            run = subprocess.run(base+[path,"--known-through","2026-03-14"],cwd=ROOT,capture_output=True)
            self.assertEqual(run.returncode,code,run.stderr)
            self.assertEqual(json.loads(run.stdout)["history_preserved"],code==0)


class HistoricalCutoffBudgetTests(unittest.TestCase):
    def test_future_only_growth_does_not_consume_historical_budget(self):
        from datetime import date, timedelta
        from asof_guard import plan_changes
        base = dict(source_id="old", fact="refund", value=30,
                    effective_from="2026-01-01", known_from="2025-12-01")
        future = []
        for i in range(150):
            day = (date(2026, 4, 1) + timedelta(days=i * 3)).isoformat()
            future.append(dict(source_id=f"future-{i}", fact="refund", value=30,
                               effective_from=day, known_from=day))
        old = Corpus.from_json([base])
        new = Corpus.from_json([base, *future])
        with self.assertRaises(ContractError):
            plan_changes(old, new, limit=10000)
        result = audit_history(old, new, known_through="2026-02-01", limit=906)
        self.assertEqual(result["queries_checked"], 906)
        self.assertTrue(result["history_preserved"])
        with self.assertRaises(ContractError):
            audit_history(old, new, known_through="2026-02-01", limit=905)
        changed = Corpus.from_json([{**base, "value": 31}, *future])
        result = audit_history(old, changed, known_through="2026-02-01", limit=906)
        self.assertEqual(result["queries_checked"], 906)
        self.assertFalse(result["history_preserved"])
        self.assertTrue(all(r["changed_fields"] == ["value"] for r in result["changes"]))
        self.assertTrue(all(r["query"]["known_on"] <= "2026-02-01" for r in result["changes"]))
        with tempfile.TemporaryDirectory() as tmp:
            oldfile, newfile = Path(tmp)/"old.json", Path(tmp)/"new.json"
            oldfile.write_text(json.dumps([base]), encoding="utf-8")
            newfile.write_text(json.dumps([base, *future]), encoding="utf-8")
            args = [sys.executable, "-m", "asof_guard", "audit-history",
                    str(oldfile), str(newfile), "--known-through", "2026-02-01", "--limit"]
            good = subprocess.run(args+["906"], cwd=ROOT, capture_output=True)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout)["queries_checked"], 906)
            bad = subprocess.run(args+["905"], cwd=ROOT, capture_output=True)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(bad.stdout, b"")

    def test_cutoff_matrix_matches_previous_reference_and_full_day_oracle(self):
        import random
        from datetime import date
        from asof_guard import Query, plan_changes
        from asof_guard.core import canonical
        rng = random.Random(2671)
        def stamp(day):
            return f"2026-01-{day:02d}"
        def record(i):
            e, k = rng.randrange(2, 8), rng.randrange(2, 8)
            return dict(source_id=f"id-{i}", fact=rng.choice(["a", "b"]),
                        value=rng.choice([True, 1, 1.0, "1", 2]),
                        effective_from=stamp(e), known_from=stamp(k),
                        effective_to=stamp(rng.randrange(e+1, 10)) if rng.random()<.5 else None,
                        known_to=stamp(rng.randrange(k+1, 10)) if rng.random()<.5 else None)
        def oracle(rows, f, e, k):
            eligible = sorted((r for r in rows if r["fact"] == f and
                r["effective_from"] <= e and (not r["effective_to"] or e < r["effective_to"]) and
                r["known_from"] <= k and (not r["known_to"] or k < r["known_to"])),
                key=lambda r: r["source_id"])
            if not eligible:
                return ("abstain", "NO_ELIGIBLE_SOURCE", (), None)
            if len(eligible)>1:
                return ("abstain", "AMBIGUOUS_SOURCE", tuple(r["source_id"] for r in eligible), None)
            return ("answer", "ELIGIBLE_SOURCE", (eligible[0]["source_id"],),
                    canonical(eligible[0]["value"]))
        for _ in range(160):
            before = [record(i) for i in range(5) if rng.random()>.2]
            after = [r if rng.random()>.4 else record(int(r["source_id"].split("-")[1]))
                     for r in before if rng.random()>.25]
            after += [record(10)] if rng.random()>.3 else []
            old, new = Corpus.from_json(before), Corpus.from_json(after)
            n = rng.randrange(1, 11)
            cutoff = stamp(n)
            report = audit_history(old, new, known_through=cutoff)
            full = plan_changes(old, new)
            selected = {}
            for case in (full["query_plan"] or {"cases": []})["cases"]:
                q = Query.from_dict(case["query"])
                if q.known_on <= date.fromisoformat(cutoff):
                    selected[q.case_id] = q
                q = Query(q.fact, q.effective_on, date.fromisoformat(cutoff))
                selected[q.case_id] = q
            legacy = []
            for q in sorted(selected.values(), key=lambda q:(q.fact,q.effective_on,q.known_on)):
                left, right = old.decide(q).as_dict(), new.decide(q).as_dict()
                fields = [key for key in ("status","value","source_ids","reason")
                          if canonical(left[key]) != canonical(right[key])]
                if fields:
                    legacy.append(dict(case_id=q.case_id, query=q.as_dict(),
                                       changed_fields=fields, previous=left, current=right))
            self.assertEqual(report["queries_checked"], len(selected))
            self.assertEqual(report["changes"], legacy)
            self.assertEqual(report["changed_facts"], full["changed_facts"])
            changed = any(oracle(before, f, stamp(e), stamp(k)) != oracle(after, f, stamp(e), stamp(k))
                          for f in ("a","b") for e in range(1,11) for k in range(1,n+1))
            self.assertEqual(report["history_preserved"], not changed)
