"""A stricter generation contract for structured AI answers."""
from typing import Any


def response_schema() -> dict[str, Any]:
    """Return a fresh JSON Schema (Draft 2020-12) for generated responses.

    This is a generation target, not the grader's input grammar. It requires
    explicit null on abstention and one or more distinct citations on answers,
    so common structural failures can be prevented rather than silently fixed.
    It contains no expected values, allowed source IDs or query-specific gold.
    Providers vary in supported JSON Schema features; always grade actual output.
    """
    def branch(status, value, ids):
        return {
            "type": "object",
            "properties": {
                "status": {"const": status},
                "value": value,
                "source_ids": ids,
            },
            "required": ["status", "value", "source_ids"],
            "additionalProperties": False,
        }

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "oneOf": [
            branch("answer", {"type": ["string", "number", "boolean"]}, {
                "type": "array", "minItems": 1, "uniqueItems": True,
                "items": {"type": "string", "minLength": 1, "pattern": r"^\S(?:[\s\S]*\S)?(?![\s\S])"},
            }),
            branch("abstain", {"type": "null"}, {
                "type": "array", "maxItems": 0, "items": {"type": "string"},
            }),
        ],
    }
