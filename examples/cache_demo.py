"""Offline demonstration of a knowledge-cutoff cache-key regression."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from asof_guard import Corpus, capture_suite
from asof_guard.demo import retrieve


class CachedRetriever:
    """Freeze a source snapshot; cache actual responses from correct retrieval."""

    def __init__(self, rows, *, complete_key):
        self.rows = deepcopy(rows)
        self.complete_key = complete_key
        self.responses = {}
        self.misses = 0

    def __call__(self, query):
        key = (query["fact"], query["effective_on"])
        if self.complete_key:
            key += (query["known_on"],)
        if key not in self.responses:
            self.misses += 1
            self.responses[key] = retrieve(self.rows, query, point_in_time=True)
        return deepcopy(self.responses[key])


def capture(rows, *, complete_key, warm):
    corpus = Corpus.from_json(rows)
    retriever = CachedRetriever(rows, complete_key=complete_key)
    # Warm using only public query fields, not expected decisions. Reverse
    # the order of knowledge cutoffs while keeping all query identities fixed.
    if warm not in ("oldest", "newest"):
        raise ValueError("warm must be oldest or newest")
    queries = sorted((case["query"] for case in corpus.query_cases()),
                     key=lambda q: q["known_on"], reverse=warm == "newest")
    for query in queries:
        retriever(query)
    return capture_suite(corpus, retriever)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path,
                        default=Path(__file__).with_name("corpus.json"))
    parser.add_argument("--key", choices=("effective-only", "both-dates"), required=True)
    parser.add_argument("--warm", choices=("oldest", "newest"), required=True)
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, complete_key=args.key == "both-dates", warm=args.warm),
                     indent=2))


if __name__ == "__main__":
    main()
