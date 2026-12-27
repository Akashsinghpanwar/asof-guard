"""Validate full coverage and exact grading against a Promptfoo JSON export."""
import argparse
import json
from pathlib import Path

from asof_guard import ContractError, Query, grade, grade_suite
from examples.promptfoo_demo.assertion import CORPUS, unique


def verify(data, mode):
    if mode not in ("effective-only", "as-of"):
        raise ContractError("Unknown retrieval mode.")
    results = data["results"]["results"]
    stats = data["results"]["stats"]
    if stats["errors"] != 0 or not isinstance(results, list):
        raise ContractError("Promptfoo export contains execution errors.")
    observations = []
    for row in results:
        if row["provider"]["label"] != mode or row["response"].get("error"):
            raise ContractError("Unexpected provider or response error.")
        query = Query.from_dict({k:row["vars"][k] for k in ("fact","effective_on","known_on")})
        output = row["response"]["output"]
        response = json.loads(output, object_pairs_hook=unique) if isinstance(output, str) else output
        actual = grade(CORPUS, query, response)
        if row["success"] is not actual["passed"]:
            raise ContractError("Exported Promptfoo pass differs from evidence grader.")
        if row["namedScores"] != {"value_correct":int(actual["value_ok"]),
                                  "evidence_correct":int(actual["evidence_ok"])}:
            raise ContractError("Exported Promptfoo metrics differ from evidence grader.")
        observations.append({"case_id":query.case_id,"query":query.as_dict(),"response":response})
    report = grade_suite(CORPUS, {"corpus_sha256":CORPUS.sha256,"observations":observations},
                         require_complete=True)
    if not report["coverage"]["complete"]:
        raise ContractError("Missing or unexpected boundary cases.")
    summary = report["summary"]
    expected = (15,27,15) if mode=="effective-only" else (36,36,36)
    if tuple(summary[k] for k in ("passed","value_correct","evidence_correct")) != expected:
        raise ContractError("Unexpected synthetic replay summary.")
    if stats["successes"] != summary["passed"] or stats["failures"] != summary["total"]-summary["passed"]:
        raise ContractError("Promptfoo aggregate counts differ from validated matrix.")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("effective-only","as-of"))
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(json.loads(args.results.read_text(encoding="utf-8"), object_pairs_hook=unique), args.mode)
    except (ContractError, OSError, ValueError, TypeError, KeyError):
        parser.exit(2, "Promptfoo export failed validation.\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
