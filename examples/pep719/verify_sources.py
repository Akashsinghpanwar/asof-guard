"""Optional provenance audit of pinned public-domain PEP 719 revisions."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
FIELDS = {"3.13.0 beta 1": "beta1_date", "3.13.0 final": "final_date"}


def verify_snapshot(snapshot, data: bytes):
    if hashlib.sha256(data).hexdigest() != snapshot["sha256"]:
        raise ValueError("pinned revision hash mismatch")
    lines = data.decode("utf-8").splitlines()
    status = None
    facts = {}
    for line in lines:
        if line.strip() in ("Actual:", "Expected:"):
            status = line.strip().rstrip(":").lower()
        for label, key in FIELDS.items():
            if line.startswith(f"- {label}:"):
                if key in facts:
                    raise ValueError("duplicate milestone")
                date = re.search(r"\b\d{4}-\d{2}-\d{2}\b", line)
                if date is None:
                    raise ValueError("missing milestone date")
                facts[key] = date.group()
                if key == "final_date":
                    facts["final_status"] = status
    if facts != snapshot["facts"]:
        raise ValueError("pinned milestone values differ")
    if not any("public domain or under the CC0-1.0-Universal" in line for line in lines):
        raise ValueError("expected public-domain/CC0 notice unavailable")
    return facts


def main():
    snapshots = json.loads((HERE / "snapshots.json").read_text(encoding="utf-8"))
    for s in snapshots:
        sha = s["commit_sha"]
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("invalid pinned commit")
        url = f"https://raw.githubusercontent.com/python/peps/{sha}/peps/pep-0719.rst"
        with urlopen(url, timeout=20) as response:
            data = response.read(1_000_001)
        if len(data) > 1_000_000:
            raise ValueError("unexpectedly large PEP source")
        verify_snapshot(s, data)
        print(f"{sha}: verified SHA-256, three extracted facts, and license notice")


if __name__ == "__main__":
    main()
