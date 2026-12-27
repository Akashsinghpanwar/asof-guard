"""Recompute the recorded smoke audit from raw model completions (no model calls)."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, ContractError, Query, grade
from examples.local_llm_demo import HERE, SMOKE, parse_completion


def verify(data, raw):
    corpus = Corpus.from_json(raw)
    if data["corpus_sha256"] != corpus.sha256 or data["mode"] not in ("as-of","effective-only"):
        raise ContractError("Mismatched corpus or retrieval mode.")
    expected_queries=[Query.from_dict(dict(fact="refund_days",effective_on=e,known_on=k)) for e,k in SMOKE]
    if len(data["results"])!=len(expected_queries):
        raise ContractError("Incomplete smoke audit.")
    valid=[]
    for row,q in zip(data["results"],expected_queries):
        if row["case_id"]!=q.case_id or row["query"]!=q.as_dict():
            raise ContractError("Mismatched case in audit.")
        if row["completion"] is None:
            actual_grade=None
            error="LOCAL_CALL_FAILED"
        else:
            try:
                actual_grade=grade(corpus,q,parse_completion(row["completion"]))
                error=None
            except (ContractError,TypeError,KeyError):
                actual_grade=None
                error="INVALID_MODEL_RESPONSE"
        if row["grade"]!=actual_grade or row["error"]!=error:
            raise ContractError("Recorded grade or error does not match completion.")
        if actual_grade is not None:
            valid.append(actual_grade)
    summary={"attempted":len(expected_queries),"valid":len(valid),"invalid":len(expected_queries)-len(valid),
             "passed":sum(g["passed"] for g in valid),"value_correct":sum(g["value_ok"] for g in valid),
             "evidence_correct":sum(g["evidence_ok"] for g in valid)}
    if summary!=data["summary"]:
        raise ContractError("Recorded summary differs from raw audit.")
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit",type=Path)
    args=parser.parse_args()
    try:
        report=json.loads(args.audit.read_text(encoding="utf-8"))
        raw=json.loads((HERE/"corpus.json").read_text(encoding="utf-8"))
        print(json.dumps(verify(report,raw)))
    except (ContractError,ValueError,OSError,KeyError,TypeError):
        parser.exit(2,"Audit verification failed.\n")


if __name__=="__main__":
    main()
