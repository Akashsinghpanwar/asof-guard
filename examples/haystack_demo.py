"""Haystack BM25 plus PromptBuilder: version filters and actual serialized evidence.

Offline replay from public or synthetic scalar facts; no generator is called.
"""
from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path

# This standalone demo never opts into external telemetry.
os.environ["HAYSTACK_TELEMETRY_ENABLED"] = "False"
from haystack import Document, Pipeline
from haystack.components.builders import PromptBuilder
from haystack.components.retrievers.in_memory import InMemoryBM25Retriever
from haystack.document_stores.in_memory import InMemoryDocumentStore

from asof_guard import Corpus, capture_context_suite, grade_context_suite

OPEN_END = date.max.toordinal() + 1
MODES = ("effective-only", "as-of", "stale-context")


def build_pipeline(corpus):
    store = InMemoryDocumentStore()
    documents = [Document(id=r.source_id, content=r.fact,
                          meta={"fact": r.fact, "value": r.value,
                                "effective_from": r.effective_from.toordinal(),
                                "effective_to": r.effective_to.toordinal() if r.effective_to else OPEN_END,
                                "known_from": r.known_from.toordinal(),
                                "known_to": r.known_to.toordinal() if r.known_to else OPEN_END})
                 for r in corpus.records]
    store.write_documents(documents)
    pipe = Pipeline()
    pipe.add_component("retrieve", InMemoryBM25Retriever(document_store=store))
    return pipe, len(documents)


def interval(prefix, point):
    return [{"field": "meta."+prefix+"_from", "operator": "<=", "value": point},
            {"field": "meta."+prefix+"_to", "operator": ">", "value": point}]


def retrieve(pipe, total, query, *, point_in_time):
    conditions = [{"field": "meta.fact", "operator": "==", "value": query["fact"]}]
    conditions.extend(interval("effective", date.fromisoformat(query["effective_on"]).toordinal()))
    if point_in_time:
        conditions.extend(interval("known", date.fromisoformat(query["known_on"]).toordinal()))
    # Require both filters at retrieval time, not after limiting the returned hits.
    # The baseline requests all hits in this tiny fixed manifest and explicitly
    # prefers latest knowledge; this is a controlled ordering, not BM25 quality.
    result = pipe.run({"retrieve": {"query": query["fact"], "top_k": 2 if point_in_time else total,
                                    "filters": {"operator": "AND", "conditions": conditions}}})
    docs = result["retrieve"]["documents"]
    if not docs or (point_in_time and len(docs) != 1):
        return []
    return docs if point_in_time else [max(docs, key=lambda doc: doc.meta["known_from"])]


def render_context(builder, documents):
    # Use Haystack's actual PromptBuilder output at the model-facing boundary.
    # The toy prompt is just JSON, so IDs can be recovered without guessing
    # from natural language or from the scripted answer.
    cards = [{"source_id": doc.id, "fact": doc.meta["fact"], "value": doc.meta["value"]}
             for doc in documents]
    prompt = builder.run(cards=cards)["prompt"]
    return json.loads(prompt)


def scripted_answer(cards):
    if not cards:
        return {"status": "abstain", "source_ids": []}
    return {"status": "answer", "value": cards[0]["value"], "source_ids": [cards[0]["source_id"]]}


def capture(rows, *, mode):
    if mode not in MODES:
        raise ValueError("unknown Haystack replay mode")
    corpus = Corpus.from_json(rows)
    pipe, total = build_pipeline(corpus)
    builder = PromptBuilder(template="{{ cards | tojson }}", required_variables=["cards"])

    def respond(query):
        actual_cards = render_context(builder, retrieve(pipe, total, query,
                                                       point_in_time=mode == "as-of"))
        # Counterfactual only: fix the scripted response to the result of the
        # corrected retrieval, while degrading the actual model-facing context.
        # This is not a claim that a generator could produce that response.
        answer_cards = (render_context(builder, retrieve(pipe, total, query, point_in_time=True))
                        if mode == "stale-context" else actual_cards)
        return {"response": scripted_answer(answer_cards),
                "context_source_ids": [card["source_id"] for card in actual_cards]}

    return capture_context_suite(corpus, respond)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).with_name("corpus.json"))
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--capture", action="store_true", help="print paired captures, not graded result")
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    observations, contexts = capture(rows, mode=args.mode)
    if args.capture:
        result = {"observations": observations, "contexts": contexts}
    else:
        result = grade_context_suite(Corpus.from_json(rows), observations, contexts)
    print(json.dumps(result, indent=2))
    return 0 if args.capture or result["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
