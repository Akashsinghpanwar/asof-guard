"""Generate typed Parquet copies of the existing PEP 719 evaluation rows."""
from __future__ import annotations

import argparse
from pathlib import Path

from examples.pep719.export_dataset import rows


def table(kind):
    import pyarrow as pa

    if kind == "queries":
        fields = [pa.field(name, pa.string(), nullable=False)
                  for name in ("case_id", "corpus_sha256", "effective_on", "fact", "known_on")]
    elif kind == "labels":
        fields = [pa.field(name, pa.string(), nullable=False)
                  for name in ("case_id", "corpus_sha256", "expected_reason")]
        fields.extend([pa.field("expected_source_ids", pa.list_(pa.string()), nullable=False),
                       pa.field("expected_status", pa.string(), nullable=False),
                       pa.field("expected_value", pa.string(), nullable=True)])
    else:
        raise ValueError("kind must be queries or labels")
    return pa.Table.from_pylist(list(rows(kind)), schema=pa.schema(fields))


def write(kind, output):
    import pyarrow.parquet as pq

    # No silent overwriting of an existing artifact.
    data = table(kind)
    with Path(output).open("xb") as stream:
        pq.write_table(data, stream, compression="snappy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("queries", "labels"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        write(args.kind, args.output)
    except FileExistsError:
        parser.error("output already exists; choose a new path")
    except ImportError:
        parser.error("install optional pyarrow to export Parquet")


if __name__ == "__main__":
    main()
