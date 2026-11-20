"""CSV formula-injection guard shared by every CSV SSCC writes (Findings export, report export, packages)."""

from __future__ import annotations

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_cell(value: object) -> str:
    """Formula-looking cells are prefixed with an apostrophe so spreadsheets show them as text."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text
