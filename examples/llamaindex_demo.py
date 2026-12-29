"""LlamaIndex local retrieval: preserve exact version identities before grading."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

from llama_index.core import VectorStoreIndex
from llama_index.core.embeddings import MockEmbedding
from llama_index.core.schema import QueryBundle, TextNode
from llama_index.core.vector_stores import MetadataFilter, MetadataFilters, FilterOperator

from asof_guard import Corpus, capture_suite

OPEN_END = date.max.toordinal() + 1


def build_index(corpus: Corpus):
    # Explicit synthetic vectors isolate metadata filtering. The cosine score
    # for [1, 0] is highest for the newest known revision. No embedding model
    # or LLM is contacted.
    start = min((r.known_from.toordinal() for r in corpus.records), default=1)
    end = max((r.known_from.toordinal() for r in corpus.records), default=1)
    span = max(end - start, 1)
    nodes = []
    for record in corpus.records:
        meta = {"fact": record.fact, "value": record.value,
                "effective_from": record.effective_from.toordinal(),
                "effective_to": record.effective_to.toordinal() if record.effective_to else OPEN_END,
                "known_from": record.known_from.toordinal(),
                "known_to": record.known_to.toordinal() if record.known_to else OPEN_END}
        nodes.append(TextNode(id_=record.source_id, text=f"{record.fact}: {record.value}",
                              metadata=meta, embedding=[1.0, (end-meta["known_from"])/span]))
    return VectorStoreIndex(nodes, embed_model=MockEmbedding(embed_dim=2))


def interval_filters(prefix, cutoff):
    return [
        MetadataFilter(key=prefix + "_from", operator=FilterOperator.LTE, value=cutoff),
        MetadataFilter(key=prefix + "_to", operator=FilterOperator.GT, value=cutoff),
    ]


def retrieve(index, query, *, point_in_time):
    filters = [MetadataFilter(key="fact", operator=FilterOperator.EQ, value=query["fact"])]
    filters.extend(interval_filters("effective", date.fromisoformat(query["effective_on"]).toordinal()))
    if point_in_time:
        filters.extend(interval_filters("known", date.fromisoformat(query["known_on"]).toordinal()))
    retriever = index.as_retriever(filters=MetadataFilters(filters=filters),
                                  similarity_top_k=2 if point_in_time else 1)
    hits = retriever.retrieve(QueryBundle(query_str=query["fact"], embedding=[1.0, 0.0]))
    # Two eligible hits in a fact scope are ambiguous; do not pick one.
    if not hits or (point_in_time and len(hits) != 1):
        return {"status": "abstain", "source_ids": []}
    # Emit actual retrieved node identity and value, never the evaluator's
    # chosen reference. This is a scripted extraction, not LLM generation.
    hit = hits[0].node
    return {"status": "answer", "value": hit.metadata["value"],
            "source_ids": [hit.node_id]}


def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    index = build_index(corpus)
    return capture_suite(corpus, lambda q: retrieve(index, q, point_in_time=point_in_time))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).with_name("corpus.json"))
    parser.add_argument("--mode", choices=("effective-only", "as-of"), required=True)
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, point_in_time=args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
