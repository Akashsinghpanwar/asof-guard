"""Three controlled captures; one deliberately emits a future citation."""
import argparse
from pathlib import Path
import json
from uuid import uuid4

from asof_guard import Corpus, capture_suite
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


def capture_trials(rows, *, inject_failure):
    corpus = Corpus.from_json(rows)
    # Three separate callback captures. The induced failure is intentional;
    # these are not stochastic model runs.
    trials = []
    for trial in range(1, 4):
        def respond(q):
            answer = retrieve(rows, q, point_in_time=True)
            if (inject_failure and trial == 2 and q == {
                    "fact": "refund_days", "effective_on": "2026-01-01",
                    "known_on": "2026-03-14"}):
                return {"status": "answer", "value": 30, "source_ids": ["refund-v1-closed"]}
            return answer
        trials.append(capture_suite(corpus, respond, capture_id=uuid4().hex))
    return trials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fix", action="store_true", help="remove the induced second-trial error")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = json.loads((ROOT / "corpus.json").read_text())
    for index, trial in enumerate(capture_trials(rows, inject_failure=not args.fix), 1):
        path = args.output / f"trial-{index}.json"
        # Keep previously captured evidence intact.
        with path.open("x", encoding="utf-8") as stream:
            json.dump(trial, stream, indent=2)
            stream.write("\n")


if __name__ == "__main__":
    main()
