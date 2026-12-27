"""Local deterministic provider for Promptfoo; receives only query fields."""
import json
from pathlib import Path

from examples.retrieval_demo import retrieve

HERE = Path(__file__).resolve().parents[1]
RAW = json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))


def call_api(prompt, options, context):
    mode = options.get("config", {}).get("mode")
    if mode not in ("effective-only", "as-of"):
        return {"error": "Invalid retrieval mode."}
    try:
        query = json.loads(prompt)
        if set(query) != {"fact", "effective_on", "known_on"}:
            raise ValueError("Unexpected query fields")
        result = retrieve(RAW, query, point_in_time=mode == "as-of")
    except (TypeError, ValueError, KeyError):
        return {"error": "Invalid query."}
    return {"output": json.dumps(result, ensure_ascii=False)}
