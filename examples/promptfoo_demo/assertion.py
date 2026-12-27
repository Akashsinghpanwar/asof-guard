"""Promptfoo custom assertion: exact value and eligible evidence, no LLM judge."""
import json
from pathlib import Path

from asof_guard import Corpus, ContractError, Query, grade

HERE = Path(__file__).resolve().parents[1]
CORPUS = Corpus.from_json(json.loads((HERE / "corpus.json").read_text(encoding="utf-8")))


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Duplicate JSON key.")
        result[key] = value
    return result


def get_assert(output, context):
    try:
        vars = context["vars"]
        query = Query.from_dict({k: vars[k] for k in ("fact", "effective_on", "known_on")})
        if vars["corpus_sha256"] != CORPUS.sha256 or vars["case_id"] != query.case_id:
            raise ContractError("Mismatched case identity.")
        # The provider output, not the expected answer or retrieved set.
        observed = json.loads(output, object_pairs_hook=unique) if isinstance(output, str) else output
        result = grade(CORPUS, query, observed)
    except (ContractError, TypeError, KeyError, ValueError):
        return {"pass": False, "score": 0, "reason": "Invalid structured response or case identity.",
                "named_scores": {"value_correct": 0, "evidence_correct": 0}}
    return {"pass": result["passed"], "score": int(result["passed"]),
            "reason": ", ".join(result["issues"]) if result["issues"] else "Evidence contract passed.",
            "named_scores": {"value_correct": int(result["value_ok"]),
                             "evidence_correct": int(result["evidence_ok"])}}
