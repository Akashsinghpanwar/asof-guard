"""Three independent scripted captures; one uncited future context leak."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from asof_guard import Corpus, capture_context_suite
from asof_guard.demo import context_ids, knowledge_cards, retrieve

ROOT = Path(__file__).resolve().parents[1]
TARGET = {"fact": "refund_days", "effective_on": "2026-01-01", "known_on": "2026-03-14"}


def capture_trials(rows, *, inject_failure, query_plan=None):
    corpus = Corpus.from_json(rows)
    trials = []
    for trial in range(1, 4):
        def respond(query):
            # The prompt is serialized and logged independently of its fixed
            # scripted answer. This does not run a model.
            cards = knowledge_cards(rows, query, contaminated=(
                inject_failure and trial == 2 and query == TARGET))
            return {"response": retrieve(rows, query, point_in_time=True),
                    "context_source_ids": context_ids(cards)}
        trials.append(capture_context_suite(corpus, respond, capture_id=uuid4().hex,
                                            query_plan=query_plan))
    return trials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fix", action="store_true")
    args = parser.parse_args()
    rows = json.loads((ROOT/"corpus.json").read_text(encoding="utf-8"))
    args.output.mkdir(parents=True)
    for index, (obs, ctx) in enumerate(capture_trials(rows, inject_failure=not args.fix), 1):
        for name, artifact in (("observations", obs), ("contexts", ctx)):
            with (args.output/f"trial-{index}-{name}.json").open("x", encoding="utf-8") as stream:
                json.dump(artifact, stream, indent=2)
                stream.write("\n")


if __name__ == "__main__":
    main()
