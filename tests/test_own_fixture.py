"""Compare the limited browser starter with the actual strict Python grader."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from asof_guard import Corpus, Query, grade

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(shutil.which("node"), "Node.js required for browser parity")
class OwnFixtureTest(unittest.TestCase):
    def test_browser_parity(self):
        script = """
const fs=require('fs'), vm=require('vm'), assert=require('assert/strict');
const src=fs.readFileSync('docs/check.html','utf8').match(/<script>([\\s\\S]*?)<\\/script>/)[1];
const c=vm.createContext({});vm.runInContext(src,c);
const cases=[];
for(const old of ['0','30'])for(const next of ['30','45'])
for(const asof of ['2025-12-31','2026-01-01','2026-03-15'])
for(const cutoff of ['2025-11-30','2025-12-01','2026-03-14','2026-03-15'])
for(const status of ['answer','abstain'])
for(const observed of ['0','30','45'])
for(const citation of ['','old','new']) {
 const row={effective:'2026-01-01',published:'2025-12-01',corrected:'2026-03-15',old,new:next,asof,cutoff,status,observed,citation};
 cases.push(c.checkOwn(row));
}
for(const change of [{old:'1.2'},{asof:'2026-02-30'},{asof:'0000-01-01'},{corrected:'2025-12-01'},{citation:'other'},{old:'1000001'},{observed:''}])
 assert.throws(()=>c.checkOwn({effective:'2026-01-01',published:'2025-12-01',corrected:'2026-03-15',old:'30',new:'30',asof:'2026-02-10',cutoff:'2026-02-10',status:'answer',observed:'30',citation:'new',...change}));
const good=c.checkOwn({effective:'2026-01-01',published:'2025-12-01',corrected:'2026-03-15',old:'30',new:'30',asof:'2026-02-10',cutoff:'2026-02-10',status:'answer',observed:'30',citation:'old'});
console.log(JSON.stringify({cases,code:c.pythonCase(good.case)}));
"""
        data = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT, text=True))
        self.assertEqual(len(data["cases"]), 864)
        for record in data["cases"]:
            case = record["case"]
            actual = grade(Corpus.from_json(case["corpus"]), Query.from_dict(case["query"]), case["observed"])
            self.assertEqual({k: record[k] for k in ("passed","value_ok","evidence_ok","issues")},
                             {k: actual[k] for k in ("passed","value_ok","evidence_ok","issues")})
        actual = json.loads(subprocess.check_output([sys.executable, "-c", data["code"]], cwd=ROOT, text=True))
        self.assertTrue(actual["passed"])
