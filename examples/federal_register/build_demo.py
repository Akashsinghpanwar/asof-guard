"""Generate a standalone HTML walkthrough using actual AsOf Guard reports."""
import argparse
import json
from pathlib import Path
from uuid import uuid4
from asof_guard import capture_context_suite, grade_context_suite
from examples.federal_register.replay import make_fixture, response_for

HERE=Path(__file__).resolve().parent
TARGET=HERE.parents[1]/"docs"/"register.html"
MODES={"latest":"Newest notice, regardless of date",
       "clean":"Only the eligible notice",
       "future":"Correct answer + a future notice",
       "stale":"Correct answer + older notices"}

def model():
    corpus,plan,expected=make_fixture()
    sources=json.loads((HERE/"sources.json").read_text())
    cases=[{"query":e["query"],"expected":{}, "modes":{}} for e in plan["cases"]]
    for c in cases:
        q=c["query"]
        value,sid=expected[(q["fact"],q["effective_on"],q["known_on"])]
        c["expected"]={"value":value,"source_ids":[sid] if sid else [],"status":"answer" if sid else "abstain"}
    summaries={}
    for mode in MODES:
        pair=capture_context_suite(corpus,lambda q:response_for(q,mode,sources),
                                   query_plan=plan,capture_id=uuid4().hex)
        report=grade_context_suite(corpus,*pair,query_plan=plan,require_capture_id=True,require_known_context=True)
        stronger=grade_context_suite(corpus,*pair,query_plan=plan,require_capture_id=True,require_eligible_fact_context=True)
        summaries[mode]={"known":report["summary"],"eligible":stronger["summary"]}
        for c,r,s,obs,ctx in zip(cases,report["results"],stronger["results"],pair[0]["observations"],pair[1]["contexts"]):
            assert c["query"]==r["query"]==s["query"]
            c["modes"][mode]={"response":obs["response"],"context":ctx["source_ids"],
                "value_ok":r["value_ok"],"evidence_ok":r["evidence_ok"],
                "knowledge_ok":r["context_knowledge_ok"],"known_passed":r["passed"],
                "eligible_ok":s["context_fact_eligibility_ok"],"eligible_passed":s["passed"],
                "known_issues":r["issues"],"eligible_issues":s["issues"]}
    return {"sources":sources,"cases":cases,"modes":MODES,"summaries":summaries}

def render():
    t=(HERE/"demo_template.html").read_text(encoding="utf-8")
    assert t.count("__REGISTER_DATA__")==1
    return t.replace("__REGISTER_DATA__",json.dumps(model(),separators=(",",":"),ensure_ascii=True).replace("<","\\u003c"))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    html=render()
    if args.check:
        if TARGET.read_text(encoding="utf-8")!=html:
            raise SystemExit("Federal Register demo out of date")
    else:
        TARGET.write_text(html,encoding="utf-8")

if __name__=="__main__":
    main()
