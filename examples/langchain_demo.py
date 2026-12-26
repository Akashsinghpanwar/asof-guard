"""Capture real LangChain Runnable outputs on the synthetic policy fixture.

Uses local Documents and two RunnableLambda stages, no LLM, vector store,
credentials, or tracing. The chain has no access to expected answers.
"""
import argparse
import asyncio
import json
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from langsmith import tracing_context

from asof_guard import Corpus, capture_suite_async


def build_chain(rows, *, point_in_time):
    documents = tuple(Document(page_content=str(row["value"]), metadata=dict(row))
                      for row in rows)

    async def select(query):
        matches = []
        for doc in documents:
            m = doc.metadata
            effective = query["effective_on"]
            known = query["known_on"]
            if m["fact"] != query["fact"] or effective < m["effective_from"]:
                continue
            if m.get("effective_to") and effective >= m["effective_to"]:
                continue
            if point_in_time and (known < m["known_from"] or
                                  (m.get("known_to") and known >= m["known_to"])):
                continue
            matches.append(doc)
        if not matches or (point_in_time and len(matches) != 1):
            return None
        return max(matches, key=lambda doc: (
            doc.metadata["known_from"], doc.metadata["effective_from"],
            doc.metadata["source_id"]))

    async def answer(doc):
        if doc is None:
            return {"status": "abstain", "source_ids": []}
        # Cite the document actually selected, not a separately looked-up ID.
        return {"status": "answer", "value": doc.metadata["value"],
                "source_ids": [doc.metadata["source_id"]]}

    return RunnableLambda(select) | RunnableLambda(answer)


async def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    chain = build_chain(rows, point_in_time=point_in_time)
    # Prevent optional LangSmith tracing even if enabled in the environment.
    with tracing_context(enabled=False):
        return await capture_suite_async(corpus, chain.ainvoke, max_concurrency=4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("effective-only", "as-of"), required=True)
    args = parser.parse_args()
    rows = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    print(json.dumps(asyncio.run(capture(rows, point_in_time=args.mode == "as-of")), indent=2))


if __name__ == "__main__":
    main()
