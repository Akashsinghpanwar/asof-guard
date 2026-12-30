"""Optional opaque capture IDs to guard against accidental cross-run joins."""
import re
from typing import Any

from .core import ContractError


def validate_capture_id(value: Any) -> str:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise ContractError("capture_id must be a 32-character lowercase hexadecimal run identifier")
    return value


def capture_id_from(data: dict[str, Any]) -> str | None:
    return validate_capture_id(data["capture_id"]) if "capture_id" in data else None


def check_capture_pair(observations, contexts, require_capture_id):
    if type(require_capture_id) is not bool:
        raise ContractError("require_capture_id must be boolean")
    if not isinstance(observations, dict):
        raise ContractError("expected an observations object")
    left, right = capture_id_from(observations), capture_id_from(contexts)
    if left != right or (require_capture_id and left is None):
        raise ContractError("observation and context capture IDs must match and be present when required")
    return left is not None
