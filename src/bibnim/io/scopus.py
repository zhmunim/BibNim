"""Scopus CSV export ("CSV" with all fields ticked, including references)."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..countries import countries_from_affiliations
from ..models import Corpus, Record
from ..refs import parse_references



def _split(value: str, sep: str = ";") -> list[str]:
    if not isinstance(value, str) or not value.strip():
        return []
    return [p.strip() for p in value.split(sep) if p.strip()]


def _authors(row: dict) -> list[str]:
    full = row.get("Author full names") or ""
    if isinstance(full, str) and full.strip():
        # "Smith, John (12345); Doe, Ann (67890)" -> "Smith, John"
        return [re.sub(r"\s*\(\d+\)$", "", a) for a in _split(full)]
    raw = row.get("Authors") or row.get("﻿Authors") or ""
    if not isinstance(raw, str):
        return []
    if ";" in raw:
        return _split(raw)
    # Older exports: "Smith J., Doe A."
    return _split(raw, sep=",")


def read_scopus_csv(path: str | Path) -> Corpus:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    records = []
    for row in df.to_dict(orient="records"):
        refs, aliases = parse_references(_split(row.get("References", "")), "scopus")
        affs = _split(row.get("Affiliations", ""))
        year = row.get("Year", "")
        records.append(
            Record(
                title=row.get("Title", "").strip(),
                authors=_authors(row),
                year=int(year) if str(year).isdigit() else None,
                source=row.get("Source title", "").strip(),
                issn=row.get("ISSN", "").strip(),
                volume=row.get("Volume", "").strip(),
                first_page=(row.get("Page start", "") or row.get("Art. No.", "")).strip(),
                doi=row.get("DOI", ""),
                abstract="" if row.get("Abstract", "") == "[No abstract available]" else row.get("Abstract", ""),
                doc_type=row.get("Document Type", ""),
                affiliations=affs,
                countries=countries_from_affiliations(affs),
                keywords=_split(row.get("Author Keywords", "")),
                index_keywords=_split(row.get("Index Keywords", "")),
                references=refs,
                ref_aliases=aliases,
                cited_by=int(row["Cited by"]) if str(row.get("Cited by", "")).isdigit() else 0,
                language=row.get("Language of Original Document", ""),
                origin="scopus",
                origin_id=row.get("EID", ""),
            )
        )
    return Corpus(records)
