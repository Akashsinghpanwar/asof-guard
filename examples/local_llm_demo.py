"""Capture actual local chat-model responses for the synthetic refund fixture."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from urllib.error import URLError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from asof_guard import Corpus, ContractError, Query, CaptureError, capture_suite, grade

HERE = Path(__file__).resolve().parent
FIELDS = ("fact", "effective_on", "known_on")
# Selected boundary queries fixed before executing the live smoke test.
SMOKE = (
    ("2026-01-01", "2025-11-30"),
    ("2026-01-01", "2025-12-01"),
    ("2026-01-01", "2026-03-14"),
    ("2026-01-01", "2026-03-15"),
    ("2026-04-01", "2026-03-15"),
    ("2026-07-01", "2026-06-01"),
)
SCHEMA = {"type":"object","properties":{
    "status":{"type":"string","enum":["answer","abstain"]},
    "value":{"type":["integer","null"]},
    "source_ids":{"type":"array","items":{"type":"string"}}},
    "required":["status","value","source_ids"],"additionalProperties":False}


def unique(pairs):
    out = {}
    for k,v in pairs:
        if k in out:
            raise ContractError("Duplicate JSON key.")
        out[k] = v
    return out


def candidates(raw, query, mode):
    """Retrieve one actual source card, or no card, without consulting gold labels."""
    if mode not in ("effective-only","as-of"):
        raise ContractError("Unknown retrieval mode.")
    selected = []
    for row in raw:
        e,k = query["effective_on"],query["known_on"]
        if row["fact"] != query["fact"] or e < row["effective_from"] or (
                row.get("effective_to") and e >= row["effective_to"]):
            continue
        if mode=="as-of" and (k < row["known_from"] or (row.get("known_to") and k >= row["known_to"])):
            continue
        selected.append(row)
    if not selected or (mode=="as-of" and len(selected)!=1):
        return []
    return [max(selected,key=lambda r:(r["known_from"],r["effective_from"],r["source_id"]))]


def request_body(raw, query, mode, model):
    cards = candidates(raw,query,mode)
    return {
        "model":model, "temperature":0, "seed":42, "max_tokens":128, "stream":False,
        "response_format":{"type":"json_object","schema":SCHEMA},
        "messages":[{"role":"system","content":
            "Answer the refund_days question from the supplied evidence only. "
            "A record applies if effective_on is within [effective_from,effective_to) "
            "and known_on is within [known_from,known_to); missing ends are open. "
            "If no eligible record exists, abstain with null value and empty source_ids. "
            "Otherwise return the integer value and its exact source_id in source_ids. "
            "Return only JSON with status, value, source_ids."},
            {"role":"user","content":json.dumps({"query":query,"retrieved_evidence":cards},
                                               separators=(",",":"),ensure_ascii=False)}],
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def local_completion(body, port, *, timeout=90):
    # No external host, redirects, auth or proxy. This demo contacts only a
    # user-started loopback model server and never calls a paid provider.
    if type(port) is not int or not 1 <= port <= 65535:
        raise ContractError("Invalid local port.")
    opener = build_opener(ProxyHandler({}),NoRedirect())
    req = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                  data=json.dumps(body).encode(),headers={"Content-Type":"application/json"},method="POST")
    try:
        with opener.open(req,timeout=timeout) as response:
            payload = response.read(1_000_001)
        if len(payload)>1_000_000:
            raise ContractError("Local response exceeded size cap.")
        outer = json.loads(payload,object_pairs_hook=unique)
        if len(outer["choices"])!=1:
            raise ContractError("Expected one model completion.")
        choice = outer["choices"][0]
        return {"finish_reason":choice["finish_reason"],"content":choice["message"]["content"]}
    except (URLError,TimeoutError,ValueError,KeyError,TypeError,IndexError) as exc:
        raise ContractError("Local server call or model JSON failed.") from exc


def parse_completion(completion):
    if completion["finish_reason"]!="stop":
        raise ContractError("Model completion did not finish normally.")
    try:
        # Parse actual model JSON; never reconstruct citations.
        return json.loads(completion["content"],object_pairs_hook=unique)
    except (ValueError,TypeError) as exc:
        raise ContractError("Invalid model JSON.") from exc


def local_call(body, port, *, timeout=90):
    return parse_completion(local_completion(body,port,timeout=timeout))


def audit(raw,mode,port,model,full=False):
    """Preserve every attempt, including malformed model output, without inventing abstentions.

    Audit output is a diagnostic report, not an observations file accepted by
    the strict grader. Invalid rows count explicitly against all-attempt rates.
    """
    corpus=Corpus.from_json(raw)
    queries=( [Query.from_dict(c["query"]) for c in corpus.cases(limit=36)] if full
              else [Query.from_dict(dict(fact="refund_days",effective_on=e,known_on=k)) for e,k in SMOKE] )
    results=[]
    for q in queries:
        row={"case_id":q.case_id,"query":q.as_dict(),"completion":None,"grade":None,"error":None}
        try:
            row["completion"]=local_completion(request_body(raw,q.as_dict(),mode,model),port)
        except ContractError:
            row["error"]="LOCAL_CALL_FAILED"
        if row["error"] is None:
            try:
                response=parse_completion(row["completion"])
                row["grade"]=grade(corpus,q,response)
            except (ContractError,TypeError,KeyError):
                row["error"]="INVALID_MODEL_RESPONSE"
        results.append(row)
    valid=[r["grade"] for r in results if r["grade"] is not None]
    return {"mode":mode,"model":model,"corpus_sha256":corpus.sha256,
            "summary":{"attempted":len(results),"valid":len(valid),"invalid":len(results)-len(valid),
                       "passed":sum(g["passed"] for g in valid),
                       "value_correct":sum(g["value_ok"] for g in valid),
                       "evidence_correct":sum(g["evidence_ok"] for g in valid)},
            "results":results}


def capture(raw,mode,port,model,full=False):
    corpus = Corpus.from_json(raw)
    def respond(query):
        return local_call(request_body(raw,query,mode,model),port)
    if full:
        return capture_suite(corpus,respond,limit=36)
    observations=[]
    for e,k in SMOKE:
        q=Query.from_dict(dict(fact="refund_days",effective_on=e,known_on=k))
        response=respond(q.as_dict())
        grade(corpus,q,response)  # validate; never turn invalid output into abstention
        observations.append({"case_id":q.case_id,"query":q.as_dict(),"response":response})
    return {"corpus_sha256":corpus.sha256,"observations":observations}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",required=True,choices=("effective-only","as-of"))
    parser.add_argument("--port",type=int,default=8097)
    parser.add_argument("--model",default="asof-local")
    parser.add_argument("--full",action="store_true",help="capture the complete 36-case matrix instead of six smoke queries")
    parser.add_argument("--audit",action="store_true",help="emit every model attempt including invalid completions, not a strict observations file")
    args=parser.parse_args()
    raw=json.loads((HERE/"corpus.json").read_text(encoding="utf-8"))
    if args.audit:
        report=audit(raw,args.mode,args.port,args.model,args.full)
        print(json.dumps(report,indent=2))
        return 1 if report["summary"]["passed"]!=report["summary"]["attempted"] else 0
    try:
        result=capture(raw,args.mode,args.port,args.model,args.full)
    except (ContractError,CaptureError):
        print("Local model capture failed; no partial observations emitted.",file=sys.stderr)
        return 2
    print(json.dumps(result,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
