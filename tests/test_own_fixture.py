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
const textCases=[];
for(const old of ['Standard','Café 🚀'])for(const next of ['Standard','Premium'])
for(const asof of ['2025-12-31','2026-01-01','2026-03-15'])
for(const cutoff of ['2025-11-30','2025-12-01','2026-03-14','2026-03-15'])
for(const status of ['answer','abstain'])
for(const observed of ['Standard','standard','Café 🚀'])
for(const citation of ['','old','new']) {
 const row={kind:'text',effective:'2026-01-01',published:'2025-12-01',corrected:'2026-03-15',old,new:next,asof,cutoff,status,observed,citation};
 textCases.push(c.checkOwn(row));
}
const textBase={kind:'text',effective:'2026-01-01',published:'2025-12-01',corrected:'2026-03-15',old:'Standard',new:'Standard',asof:'2026-02-10',cutoff:'2026-02-10',status:'answer',observed:'Standard',citation:'old'};
for(const change of [{kind:'float'},{old:''},{old:'   '},{old:'x'.repeat(257)},{old:String.fromCharCode(0xd800)},{old:String.fromCharCode(0xdc00)},{old:'x'+String.fromCharCode(10)+'y'},{old:'x'+String.fromCharCode(0x2028)+'y'},{observed:''}])
 assert.throws(()=>c.checkOwn({...textBase,...change}));
const tricky=['  Café 🚀  ','quote '+String.fromCharCode(34).repeat(3)+' backslash '+String.fromCharCode(92),'<'+ '/script> __import__(123)', 'e'+String.fromCharCode(0x301), 'x'.repeat(256)];
const generated=tricky.map(value=>{const r=c.checkOwn({...textBase,old:value,new:value,observed:value});return {value,code:c.pythonCase(r.case)}});
assert(!c.checkOwn({...textBase,old:'Premium',observed:'Premium '}).value_ok);
assert(!c.checkOwn({...textBase,old:'é',observed:'e'+String.fromCharCode(0x301)}).value_ok);
const good=c.checkOwn({effective:'2026-01-01',published:'2025-12-01',corrected:'2026-03-15',old:'30',new:'30',asof:'2026-02-10',cutoff:'2026-02-10',status:'answer',observed:'30',citation:'old'});
console.log(JSON.stringify({cases,textCases,generated,code:c.pythonCase(good.case)}));
"""
        data = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT, text=True))
        self.assertEqual(len(data["cases"]), 864)
        self.assertEqual(len(data["textCases"]), 864)
        for record in data["cases"] + data["textCases"]:
            case = record["case"]
            actual = grade(Corpus.from_json(case["corpus"]), Query.from_dict(case["query"]), case["observed"])
            self.assertEqual({k: record[k] for k in ("passed","value_ok","evidence_ok","issues")},
                             {k: actual[k] for k in ("passed","value_ok","evidence_ok","issues")})
        actual = json.loads(subprocess.check_output([sys.executable, "-c", data["code"]], cwd=ROOT, text=True))
        self.assertTrue(actual["passed"])
        for generated in data["generated"]:
            with self.subTest(value=generated["value"]):
                self.assertTrue(generated["code"].isascii())
                result = json.loads(subprocess.check_output(
                    [sys.executable, "-c", generated["code"]], cwd=ROOT, text=True))
                self.assertTrue(result["passed"])
                self.assertEqual(result["expected"]["value"], generated["value"])

    def test_generated_gate_exits_with_optimization(self):
        script = """
const fs=require('fs'), vm=require('vm');
const src=fs.readFileSync('docs/check.html','utf8').match(/<script>([\\s\\S]*?)<\\/script>/)[1];
const c=vm.createContext({});vm.runInContext(src,c);
const base=vm.runInContext('defaults',c);
const text={kind:'text',old:'Standard',new:'Standard',observed:'Standard'};
const variants=[
 ['numeric wrong edition',{},false],
 ['numeric eligible',{citation:'old'},true],
 ['text wrong edition',text,false],
 ['text eligible',{...text,citation:'old'},true],
 ['valid abstention',{cutoff:'2025-11-30',status:'abstain',citation:''},true],
 ['false abstention',{status:'abstain',citation:''},false],
];
console.log(JSON.stringify(variants.map(([name,change,expected])=>{
 const result=c.checkOwn({...base,...change});
 return {name,expected,case:result.case,code:c.pythonCase(result.case)};
})));
"""
        variants = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT, text=True))
        for row in variants:
            case = row["case"]
            expected_report = grade(Corpus.from_json(case["corpus"]),
                                    Query.from_dict(case["query"]), case["observed"])
            self.assertEqual(expected_report["passed"], row["expected"])
            for flags in ([], ["-O"], ["-OO"]):
                with self.subTest(name=row["name"], flags=flags):
                    result = subprocess.run([sys.executable, *flags, "-c", row["code"]],
                                            cwd=ROOT, text=True, capture_output=True)
                    self.assertEqual(json.loads(result.stdout), expected_report)
                    self.assertEqual(result.returncode, 0 if row["expected"] else 1)
