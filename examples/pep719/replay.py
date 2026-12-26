"""Run an offline archive retrieval comparison on the frozen public PEP facts.

No model calls. The candidate sees only chronological snapshot facts,
the query, and the explicitly described scope, never expected answers.
"""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_suite

HERE = Path(__file__).resolve().parent


def retrieve(snapshots, query, *, as_of):
    fact = query["fact"]
    if not ("2023-05-22" <= query["effective_on"] < "2024-10-08"):
        return {"status": "abstain", "source_ids": []}
    if as_of and not ("2024-08-01" <= query["known_on"] < "2024-10-10"):
        return {"status": "abstain", "source_ids": []}
    candidates = [s for s in snapshots if fact in s["facts"] and
                  (not as_of or s["committer_utc"][:10] <= query["known_on"])]
    if not candidates:
        return {"status": "abstain", "source_ids": []}
    chosen = max(candidates, key=lambda row: row["committer_utc"])
    return {"status": "answer", "value": chosen["facts"][fact],
            "source_ids": [f"pep719/{chosen['commit_sha']}/{fact}"]}


def capture(as_of):
    snapshots = json.loads((HERE / "snapshots.json").read_text(encoding="utf-8"))
    corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text(encoding="utf-8")))
    return capture_suite(corpus, lambda query: retrieve(snapshots, query, as_of=as_of))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("latest", "as-of"))
    args = parser.parse_args()
    print(json.dumps(capture(args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
