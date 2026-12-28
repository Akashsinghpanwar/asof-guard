"""Offline toy retrieval pipeline for versioned policy facts.

The retriever sees only query fields and raw synthetic records, not the fixture
oracle. No LLM is called; this demonstrates a retrieval/citation bug, not a
model performance benchmark.
"""
import argparse
import json
from pathlib import Path

from asof_guard.demo import capture, retrieve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("effective-only", "as-of"), required=True)
    args = parser.parse_args()
    rows = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, point_in_time=args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
