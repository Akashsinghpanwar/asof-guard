"""Download exact public PEP 719 fixture files without Git or a model."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys
from urllib.request import urlopen

REVISION = "f10c5e51297405c03b431257a9f75f624120aed9"
BASE = "https://huggingface.co/datasets/akash018/asof-guard-pep719/resolve/" + REVISION + "/"
# Immutable snapshot: sizes cap reads, hashes independently match repository files.
FILES = {
    "corpus.json": (4091, "c437163dc2d42ce8e1e393e41901d9ea65ce64e161168e02481dd3230cb22ac4"),
    "queries.jsonl": (30976, "45b25db54174019b0e867ad2f8e2c46b54cba4e1a594bf735f7508b65a15bc14"),
    "labels.jsonl": (39884, "b621007400be23ac026f542d62ed3648f67ac67b7d0329a7a33236539260df44"),
    "queries.parquet": (11322, "75a1aad6b4200976f827938d519e6acc7884b0f1dad85e8b03bec8c9440320b4"),
    "labels.parquet": (12389, "968e8df43239a517e5a3379d724565803ab46ceba674b515688b14521a57da61"),
}
KINDS = {
    "queries": ("queries.jsonl", "queries.parquet"),
    "evaluator": ("corpus.json", "labels.jsonl", "labels.parquet"),
}


def download(output: Path, kind: str = "queries") -> list[str]:
    """Download a separate query or evaluator folder; never overwrite a path."""
    if kind not in KINDS:
        raise ValueError("choose queries or evaluator")
    if output.exists() or output.is_symlink():
        raise ValueError("choose a new output directory")
    verified = {}
    for name in KINDS[kind]:
        size, digest = FILES[name]
        with urlopen(BASE + name, timeout=30) as response:
            data = response.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("size or SHA-256 differs: " + name)
        verified[name] = data
    # No user-visible output is created before every remote file verifies.
    output.mkdir(exist_ok=False)
    written = []
    try:
        for name, data in verified.items():
            with (output / name).open("xb") as stream:
                written.append(output / name)
                stream.write(data)
    except OSError:
        for path in written:
            path.unlink()
        output.rmdir()
        raise
    return list(verified)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path, help="new output directory")
    p.add_argument("--kind", choices=tuple(KINDS), default="queries")
    args = p.parse_args()
    try:
        files = download(args.output, args.kind)
    except (ValueError, OSError) as exc:
        print(f"PEP 719 download refused: {exc}", file=sys.stderr)
        return 2
    print("Verified " + ", ".join(files) + " from pinned HF revision " + REVISION)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
