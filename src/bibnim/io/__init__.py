"""Importers and exporters. `read_file` picks the right parser automatically."""

from __future__ import annotations

from pathlib import Path

from ..models import Corpus
from .bibtex import read_bibtex
from .openalex import read_openalex_json, search_openalex
from .ris import read_ris, write_ris
from .scopus import read_scopus_csv
from .wos import read_wos_txt

__all__ = [
    "read_file", "read_bibtex", "read_openalex_json", "search_openalex",
    "read_ris", "write_ris", "read_scopus_csv", "read_wos_txt",
]


def detect_format(path: str | Path) -> str:
    p = Path(path)
    ext = p.suffix.lower()
    head = p.read_text(encoding="utf-8-sig", errors="ignore")[:2000]
    if ext == ".bib" or head.lstrip().startswith("@"):
        return "bibtex"
    if ext == ".ris" or "TY  - " in head:
        return "ris"
    if ext in (".json", ".jsonl"):
        return "openalex"
    if head.startswith("FN ") or "\nPT " in head or head.startswith("PT "):
        return "wos"
    if ext == ".csv" and ("Source title" in head or "EID" in head):
        return "scopus"
    if ext == ".txt":
        return "wos"
    raise ValueError(f"Could not detect the format of {p.name}; call a specific reader instead.")


_READERS = {
    "bibtex": read_bibtex, "ris": read_ris, "openalex": read_openalex_json,
    "wos": read_wos_txt, "scopus": read_scopus_csv,
}


def read_file(path: str | Path, fmt: str | None = None) -> Corpus:
    """Read any supported export. fmt: bibtex | ris | openalex | wos | scopus (auto if omitted)."""
    return _READERS[fmt or detect_format(path)](path)


def read_files(paths: list[str | Path]) -> Corpus:
    """Read and concatenate several exports (deduplicate afterwards with bibnim.review)."""
    out = Corpus()
    for p in paths:
        out = out + read_file(p)
    return out
