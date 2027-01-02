"""Strict import of trusted, explicitly typed evidence manifests from CSV."""
import csv
from typing import TextIO

from .core import ContractError, Corpus
from .json_input import bounded_loads

HEADERS = frozenset(("source_id", "fact", "value_json", "effective_from",
                     "effective_to", "known_from", "known_to"))


def import_csv(stream: TextIO) -> Corpus:
    """Read an exact-column CSV; values are JSON scalars, never inferred types.

    Blank effective_to and known_to cells mean open intervals. All other
    columns are required. In particular, an empty value_json is not a string.
    The caller must supply a trusted source and retain original provenance.
    """
    reader = csv.reader(stream, strict=True)
    rows = []
    try:
        header = next(reader, None)
        if header is None or len(header) != len(HEADERS) or set(header) != HEADERS:
            raise ContractError("CSV needs exactly source_id,fact,value_json,effective_from,effective_to,known_from,known_to columns")
        for cells in reader:
            if len(cells) != len(header):
                raise ContractError(f"CSV row ending at line {reader.line_num} has incorrect column count")
            raw = dict(zip(header, cells))
            try:
                raw["value"] = bounded_loads(raw.pop("value_json"))
            except ContractError as exc:
                raise ContractError(f"CSV row ending at line {reader.line_num}: {exc}") from None
            except ValueError as exc:
                raise ContractError(f"CSV row ending at line {reader.line_num} has invalid value_json") from exc
            for field in ("effective_to", "known_to"):
                if raw[field] == "":
                    raw[field] = None
            rows.append(raw)
    except csv.Error as exc:
        raise ContractError(f"invalid CSV near line {reader.line_num}") from exc
    if not rows:
        raise ContractError("CSV contains no evidence rows")
    return Corpus.from_json(rows)
