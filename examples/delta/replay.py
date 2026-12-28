"""Local capture against the current snapshot or a stale previous index."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_suite, plan_changes
from examples.retrieval_demo import retrieve

HERE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stale-index", action="store_true")
    args = p.parse_args()
    old = json.loads((HERE / "before.json").read_text())
    new = json.loads((HERE / "after.json").read_text())
    current = Corpus.from_json(new)
    plan = plan_changes(Corpus.from_json(old), current)["query_plan"]
    observations = capture_suite(current, lambda q: retrieve(old if args.stale_index else new,
                                                           q, point_in_time=True), query_plan=plan)
    print(json.dumps(observations, indent=2))


if __name__ == "__main__":
    main()
