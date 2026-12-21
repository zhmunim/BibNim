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
    if ext in (".xlsx", ".xls", ".zip", ".pdf", ".docx", ".png", ".jpg"):
        raise ValueError(f"{p.name}: {ext} files are not supported exports")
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


def read_files(paths: list[str | Path], skip_unknown: bool = True) -> Corpus:
    """Read and concatenate several exports (deduplicate afterwards).

    Files whose format can't be recognised (e.g. a stray .xlsx or .zip in the folder) are
    skipped with a warning when skip_unknown=True."""
    out = Corpus()
    read = 0
    for p in paths:
        p = Path(p)
        if p.is_dir():
            continue
        try:
            fmt = detect_format(p)
        except (ValueError, UnicodeDecodeError):
            if not skip_unknown:
                raise
            print(f"Skipped {p.name}: not a Scopus, Web of Science, OpenAlex, BibTeX or RIS export.")
            continue
        c = read_file(p, fmt)
        print(f"Read {len(c):>6} records from {p.name} ({fmt})")
        out = out + c
        read += 1
    if not read:
        raise ValueError("None of the files is a supported export (Scopus .csv, WoS .txt, OpenAlex .jsonl, .bib, .ris).")
    return out
