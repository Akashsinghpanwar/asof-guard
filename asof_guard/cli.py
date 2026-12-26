"""CLI: build a fixture matrix or grade observed structured responses."""
import argparse
import json
from pathlib import Path
import sys
from .core import Corpus, ContractError, Query, fields, grade


def load(path):
    def unique(pairs):
        output = {}
        for key, val in pairs:
            if key in output:
                raise ContractError(f"duplicate JSON key: {key}")
            output[key] = val
        return output
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def emit(data):
    print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))


def main(argv=None):
    p = argparse.ArgumentParser(prog="asof-guard")
    subs = p.add_subparsers(dest="command", required=True)
    cases = subs.add_parser("cases", help="generate boundary regression cases")
    cases.add_argument("corpus")
    cases.add_argument("--limit", type=int, default=10000)
    check = subs.add_parser("check", help="grade a single observed response")
    check.add_argument("corpus")
    check.add_argument("query")
    check.add_argument("response")
    suite = subs.add_parser("suite", help="grade a frozen list of observed cases")
    suite.add_argument("corpus")
    suite.add_argument("observations")
    args = p.parse_args(argv)
    try:
        corpus = Corpus.from_json(load(args.corpus))
        if args.command == "cases":
            emit({"corpus_sha256": corpus.sha256, "cases": corpus.cases(limit=args.limit)})
            return 0
        if args.command == "check":
            result = grade(corpus, Query.from_dict(load(args.query)), load(args.response))
            emit(result)
            return 0 if result["passed"] else 1
        data = load(args.observations)
        fields(data, {"corpus_sha256", "observations"})
        if data["corpus_sha256"] != corpus.sha256:
            raise ContractError("corpus digest differs from the captured observations")
        if not isinstance(data["observations"], list) or not data["observations"]:
            raise ContractError("observations must be a nonempty array")
        out = []
        for row in data["observations"]:
            fields(row, {"query", "response"})
            result = grade(corpus, Query.from_dict(row["query"]), row["response"])
            out.append({"query": row["query"], **result})
        summary = {"total": len(out), "passed": sum(x["passed"] for x in out),
                   "value_correct": sum(x["value_ok"] for x in out),
                   "evidence_correct": sum(x["evidence_ok"] for x in out)}
        emit({"corpus_sha256": corpus.sha256, "summary": summary, "results": out})
        return 0 if all(x["passed"] for x in out) else 1
    except (ContractError, OSError, ValueError, UnicodeError) as exc:
        print(f"asof-guard: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
