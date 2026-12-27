"""Reproducible synthetic multi-fact boundary generation benchmark."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from statistics import median
from time import perf_counter

from asof_guard import Corpus, Record


def run(facts=2000, repeats=3):
    if type(facts) is not int or not 1 <= facts <= 2500:
        raise ValueError("facts must be an integer between 1 and 2500")
    if type(repeats) is not int or not 1 <= repeats <= 10:
        raise ValueError("repeats must be an integer between 1 and 10")
    start = date(2024, 1, 1)
    rows = [Record(f"source-{i:05}", f"fact-{i:05}", i, start, None, start, None)
            for i in range(facts)]
    corpus = Corpus(rows)
    durations = []
    for _ in range(repeats):
        begin = perf_counter()
        cases = corpus.cases(limit=4 * facts)
        durations.append(perf_counter() - begin)
    case_digest = sha256(json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"records": facts, "cases": len(cases), "matrix_sha256": case_digest,
            "corpus_sha256": corpus.sha256, "seconds": durations, "median_seconds": median(durations)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facts", type=int, default=2000)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.facts, args.repeats), indent=2))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
