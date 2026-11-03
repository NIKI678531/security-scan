"""Parser registry and file classification."""

from __future__ import annotations

import posixpath
from typing import Any

from sscc.ingestion.parsers.base import Parser
from sscc.ingestion.parsers.codex_security import AUXILIARY_FILES, CodexSecurityParser
from sscc.ingestion.parsers.json_tools import GitleaksJsonParser, TrivyJsonParser, ZapJsonParser
from sscc.ingestion.parsers.sarif import SarifParser

PARSERS: tuple[Parser, ...] = (
    SarifParser(),
    TrivyJsonParser(),
    GitleaksJsonParser(),
    ZapJsonParser(),
    CodexSecurityParser(),
)

MACHINE_READABLE_SUFFIXES = (".sarif", ".json", ".sarif.json")
HUMAN_READABLE_SUFFIXES = (
    ".html",
    ".htm",
    ".md",
    ".markdown",
    ".txt",
    ".log",
    ".pdf",
    ".csv",
    ".xml",
    ".png",
    ".svg",
)


def classify(file_path: str) -> str:
    """``data`` (must be parsed), ``auxiliary`` (consumed by another parser) or ``human`` (stored only)."""
    lower = file_path.lower()
    base = posixpath.basename(lower)
    if base in AUXILIARY_FILES:
        return "auxiliary"
    if lower.endswith(MACHINE_READABLE_SUFFIXES):
        return "data"
    return "human"


def select_parser(file_path: str, doc: Any) -> Parser | None:
    for parser in PARSERS:
        if parser.detect(file_path, doc):
            return parser
    return None


def parser_versions() -> dict[str, str]:
    return {p.name: p.version for p in PARSERS}
