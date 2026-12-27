"""Export the frozen PEP 719 test queries or separate gold labels as JSONL."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from asof_guard import Corpus

HERE = Path(__file__).resolve().parent


def rows(kind):
    """Do not include gold fields in query rows or query fields in gold rows."""
    if kind not in ("queries", "labels"):
        raise ValueError("kind must be queries or labels")
    corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text(encoding="utf-8")))
    for case in corpus.cases():
        identity = {"corpus_sha256": corpus.sha256, "case_id": case["case_id"]}
        if kind == "queries":
            yield {**identity, **case["query"]}
        else:
            expected = case["expected"]
            yield {**identity, "expected_status": expected["status"],
                   "expected_reason": expected["reason"],
                   "expected_value": expected["value"],
                   "expected_source_ids": expected["source_ids"]}


def render(kind):
    return "".join(json.dumps(row, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":"), allow_nan=False) + "\n"
                   for row in rows(kind))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("queries", "labels"), default="queries")
    args = parser.parse_args()
    print(render(args.kind), end="")


if __name__ == "__main__":
    main()
