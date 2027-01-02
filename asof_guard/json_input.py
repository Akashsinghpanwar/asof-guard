"""Bound external JSON nesting consistently across Python decoder versions."""
from __future__ import annotations

import json
from typing import Any

from .core import ContractError

MAX_JSON_DEPTH = 64


def bounded_loads(text: str, **options: Any) -> Any:
    """Reject over-deep containers before decoding or echoing property names.

    The accepted interchange schemas are shallow. Count only structural
    brackets, not delimiters in quoted strings (including escaped quotes).
    The real JSON decoder still validates syntax, duplicate keys and other
    caller-specific policies. This is a nesting bound, not a byte/row limit.
    """
    depth = 0
    quoted = False
    escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "{[":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ContractError(f"JSON nesting exceeds limit of {MAX_JSON_DEPTH} containers")
        elif char in "}]":
            depth -= 1
            if depth < 0:
                raise ContractError("invalid JSON container structure")
    try:
        return json.loads(text, **options)
    except RecursionError:
        # Retain the fallback for runtimes with an unusually low limit.
        raise ContractError("JSON nesting exceeds the decoder limit") from None
