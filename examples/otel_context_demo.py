"""Capture versioned evidence IDs in real local OpenTelemetry SDK spans."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from asof_guard import Corpus, ContractError, Query, capture_suite, grade_context_suite
from asof_guard.core import ident
from asof_guard.context import _context_ids
from examples.retrieval_demo import retrieve

SPAN_NAME = "asof_guard.evidence_context"


def _digest(ids):
    return sha256(json.dumps(ids,ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()


def span_attributes(corpus, query, run_id, ids):
    """Compute a fingerprint before the SDK can truncate/drop attributes."""
    values=_context_ids(ids)
    return {"asof_guard.run_id":ident(run_id),
            "asof_guard.corpus_sha256":corpus.sha256,
            "asof_guard.case_id":Query.from_dict(query).case_id,
            "asof_guard.context_ids":values,
            "asof_guard.context_sha256":_digest(values)}


def contexts_from_spans(corpus, spans, *, run_id):
    """Decode our explicit application span convention, not arbitrary OTLP.

    Ignore unrelated span names; refuse same-name spans from other runs,
    duplicate case IDs, dropped/truncated or malformed attributes. Missing
    spans remain missing so complete-coverage grading detects them. The
    fingerprint detects accidental mutation, not authenticity or tampering;
    the caller must select the actual same-run observations independently.
    """
    ident(run_id)
    contexts=[]
    seen=set()
    for span in spans:
        if span.name!=SPAN_NAME:
            continue
        attrs=span.attributes
        if (span.end_time is None or span.dropped_attributes or attrs is None
                or attrs.get("asof_guard.run_id")!=run_id
                or attrs.get("asof_guard.corpus_sha256")!=corpus.sha256):
            raise ContractError("invalid or wrong-run context span")
        case_id=ident(attrs.get("asof_guard.case_id"))
        raw=attrs.get("asof_guard.context_ids")
        if type(raw) not in (list,tuple):
            raise ContractError("missing context ID sequence")
        ids=_context_ids(list(raw))
        if attrs.get("asof_guard.context_sha256")!=_digest(ids):
            raise ContractError("context span digest mismatch")
        if case_id in seen:
            raise ContractError("duplicate context span case ID")
        seen.add(case_id)
        contexts.append({"case_id":case_id,"source_ids":ids})
    return {"corpus_sha256":corpus.sha256,
            "contexts":sorted(contexts,key=lambda row:row["case_id"])}


def capture_spans(rows, *, corrected, run_id="offline-replay"):
    """Export only to memory; capture the scripted candidate separately."""
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON

    corpus=Corpus.from_json(rows)
    exporter=InMemorySpanExporter()
    provider=TracerProvider(sampler=ALWAYS_ON,resource=Resource({}),shutdown_on_exit=False)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer=provider.get_tracer("asof-guard-context-fixture")
    try:
        def candidate(query):
            # Controlled toy fixture: generate context at the input boundary,
            # then emit a separately scripted correct answer regardless of it.
            ids=retrieve(rows,query,point_in_time=corrected)["source_ids"]
            with tracer.start_as_current_span(SPAN_NAME,attributes=span_attributes(corpus,query,run_id,ids)):
                pass
            return retrieve(rows,query,point_in_time=True)
        observations=capture_suite(corpus,candidate)
        # Deliberately reverse the exporter order to exercise a key join.
        spans=list(reversed(exporter.get_finished_spans()))
        return observations,spans
    finally:
        provider.shutdown()


def replay(rows):
    corpus=Corpus.from_json(rows)
    reports={}
    for name,corrected in [("eligible",True),("latest",False)]:
        observations,spans=capture_spans(rows,corrected=corrected,run_id=name)
        contexts=contexts_from_spans(corpus,spans,run_id=name)
        report=grade_context_suite(corpus,observations,contexts)
        reports[name]={"exported_spans":len(spans),"all_passed":report["all_passed"],**report["summary"]}
    return reports


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus",type=Path,default=Path(__file__).with_name("corpus.json"))
    args=p.parse_args()
    print(json.dumps(replay(json.loads(args.corpus.read_text(encoding="utf-8"))),indent=2))


if __name__=="__main__":
    main()
