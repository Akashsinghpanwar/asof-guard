"""Create offline, provider-shaped Batch output and independently captured inputs.

No model request is made; fixed scripted answers are generated separately from
the rendered input cards. The request renderer is an illustrative local fixture,
not an uploadable provider request file.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import uuid

from asof_guard import Corpus, openai_batch_plan
from asof_guard.demo import retrieve

HERE = Path(__file__).resolve().parent
RUN_ID = "offline-replay"


def generate(directory: Path, *, fixture: str, contaminated: bool,
             endpoint: str = "responses") -> str:
    path = HERE / ("corpus.json" if fixture == "refund" else "pep719/corpus.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    corpus = Corpus.from_json(raw)
    capture_id = uuid.uuid4().hex
    plan = openai_batch_plan(corpus, run_id=RUN_ID, capture_id=capture_id, endpoint=endpoint)
    directory.mkdir(parents=False, exist_ok=False)
    (directory / "corpus.json").write_text(json.dumps(raw, indent=2)+"\n", encoding="utf-8")
    (directory / "batch-plan.json").write_text(json.dumps(plan, indent=2)+"\n", encoding="utf-8")
    (directory / "capture-id.txt").write_text(capture_id+"\n", encoding="utf-8")
    with (directory / "rendered-inputs.jsonl").open("x", encoding="utf-8") as inputs, \
         (directory / "context-rows.jsonl").open("x", encoding="utf-8") as contexts, \
         (directory / "provider-output.jsonl").open("x", encoding="utf-8") as output:
        for case in reversed(plan["cases"]):
            q = case["query"]
            # Simulated retrieval and serialization at the input boundary.
            selected = retrieve(raw, q, point_in_time=True)
            ids = selected["source_ids"]
            if contaminated:
                ids = ids + [r["source_id"] for r in raw if r["fact"] == q["fact"]
                             and r["known_from"] > q["known_on"]]
            rendered = json.dumps({"query": q, "evidence": [
                {"source_id": r["source_id"], "value": r["value"]} for r in raw
                if r["source_id"] in ids]}, separators=(",", ":"))
            inputs.write(json.dumps({"custom_id": case["custom_id"], "input": rendered})+"\n")
            # Inspect the exact serialized evidence, never emitted citations.
            visible = json.loads(rendered)["evidence"]
            contexts.write(json.dumps({"corpus_sha256": corpus.sha256, "capture_id": capture_id,
                                       "case_id": case["case_id"],
                                       "source_ids": [card["source_id"] for card in visible]})+"\n")
            # Independent deterministic stand-in for a completed provider answer.
            answer = retrieve(raw, q, point_in_time=True)
            if endpoint == "chat-completions":
                body = {"object": "chat.completion", "id": "chatcmpl_fixture",
                        "created": 0, "model": "offline-fixture", "choices": [
                            {"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": json.dumps(answer)}}]}
            else:
                body = {"object": "response", "status": "completed", "output": [
                    {"type": "message", "role": "assistant", "status": "completed",
                     "content": [{"type": "output_text", "text": json.dumps(answer)}]}]}
            output.write(json.dumps({
                "custom_id": case["custom_id"], "error": None,
                "response": {"status_code": 200, "body": body}
            })+"\n")
    return capture_id


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path, help="new output directory; must not already exist")
    p.add_argument("--fixture", choices=("refund","pep719"), default="refund")
    p.add_argument("--endpoint", choices=("responses", "chat-completions"), default="responses")
    p.add_argument("--contaminated", action="store_true", help="plant uncited future evidence")
    args = p.parse_args()
    try:
        print(generate(args.directory, fixture=args.fixture, contaminated=args.contaminated, endpoint=args.endpoint))
    except OSError:
        p.exit(2, "Could not create fixture run directory or files; use a new directory.\n")


if __name__ == "__main__":
    main()
