"""Web of Science "Plain text file" export (Full Record and Cited References)."""

from __future__ import annotations

import re
from pathlib import Path

from ..countries import countries_from_affiliations
from ..models import Corpus, Record
from ..refs import parse_references



def parse_tagged(text: str, end_tag: str = "ER") -> list[dict[str, list[str]]]:
    """Parse two-letter tagged files (WoS plaintext / MEDLINE-like) into tag -> lines."""
    records, current, tag = [], {}, None
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.startswith("   ") and tag:
            current[tag].append(line.strip())
            continue
        head = line[:2]
        if head == end_tag and line.strip() == end_tag:
            if current:
                records.append(current)
            current, tag = {}, None
            continue
        if head in ("FN", "VR", "EF") and not current:
            continue
        tag = head
        current.setdefault(tag, []).append(line[3:].strip())
    if current:
        records.append(current)
    return records


def _affiliations(lines: list[str]) -> list[str]:
    # "[Smith, J; Doe, A] Univ Oslo, Dept Informat, Oslo, Norway."
    return [re.sub(r"^\[[^\]]*\]\s*", "", ln).strip() for ln in lines]


def read_wos_txt(path: str | Path) -> Corpus:
    text = Path(path).read_text(encoding="utf-8-sig")
    records = []
    for t in parse_tagged(text):
        j = lambda tag: " ".join(t.get(tag, []))  # noqa: E731
        semi = lambda tag: [x.strip() for x in j(tag).split(";") if x.strip()]  # noqa: E731
        refs, aliases = parse_references(t.get("CR", []), "wos")
        affs = _affiliations(t.get("C1", []))
        tc = j("TC") or j("Z9")
        py = j("PY")
        if not py.isdigit():  # Early Access articles: year only in EA (e.g. "DEC 2020") or PD
            m = re.search(r"\b(19|20)\d{2}\b", j("EA") or j("PD"))
            py = m.group(0) if m else ""
        records.append(
            Record(
                title=j("TI"),
                authors=t.get("AF") or t.get("AU", []),
                year=int(py) if py.isdigit() else None,
                source=j("SO"),
                issn=j("SN") or j("EI"),
                volume=j("VL"),
                first_page=j("BP") or j("AR"),
                doi=j("DI"),
                abstract=j("AB"),
                doc_type=j("DT"),
                affiliations=affs,
                countries=countries_from_affiliations(affs),
                keywords=semi("DE"),
                index_keywords=semi("ID"),
                references=refs,
                ref_aliases=aliases,
                cited_by=int(tc) if tc.isdigit() else 0,
                language=j("LA"),
                origin="wos",
                origin_id=j("UT"),
            )
        )
    return Corpus(records)
