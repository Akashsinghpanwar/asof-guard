"""Generate a local Promptfoo config for all 36 synthetic boundary cases."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus

HERE = Path(__file__).resolve().parents[1]


def config(mode):
    if mode not in ("effective-only", "as-of"):
        raise ValueError("Unknown retrieval mode")
    corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text(encoding="utf-8")))
    cases = [{"vars": {**c["query"], "corpus_sha256": corpus.sha256,
                       "case_id": c["case_id"]}}
             for c in corpus.cases()]
    return {
        "description": "AsOf Guard synthetic boundary replay",
        "prompts": ['{"fact":"{{fact}}","effective_on":"{{effective_on}}","known_on":"{{known_on}}"}'],
        "providers": [{"id": "file://provider.py", "label": mode, "config": {"mode": mode}}],
        "defaultTest": {"assert": [{"type": "python", "value": "file://assertion.py"}]},
        "tests": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("effective-only", "as-of"))
    args = parser.parse_args()
    print(json.dumps(config(args.mode), indent=2))


if __name__ == "__main__":
    main()
