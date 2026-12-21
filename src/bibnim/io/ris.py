"""RIS import/export (Zotero, Mendeley, EndNote, Rayyan, PubMed, most databases)."""

from __future__ import annotations

import re
from pathlib import Path

from ..countries import countries_from_affiliations
from ..models import Corpus, Record

_LINE = re.compile(r"^([A-Z][A-Z0-9])  -\s?(.*)$")

_TYPE_OUT = {"article": "JOUR", "journal-article": "JOUR", "conference paper": "CONF",
             "proceedings-article": "CONF", "book": "BOOK", "book-chapter": "CHAP", "review": "JOUR"}


def _parse(text: str) -> list[dict[str, list[str]]]:
    recs, cur, last = [], {}, None
    for raw in text.splitlines():
        m = _LINE.match(raw.rstrip())
        if not m:
            if last and raw.strip():
                cur[last][-1] += " " + raw.strip()
            continue
        tag, val = m.groups()
        if tag == "ER":
            recs.append(cur)
            cur, last = {}, None
            continue
        cur.setdefault(tag, []).append(val.strip())
        last = tag
    if cur:
        recs.append(cur)
    return recs


def read_ris(path: str | Path) -> Corpus:
    records = []
    for t in _parse(Path(path).read_text(encoding="utf-8-sig")):
        first = lambda *tags: next((t[x][0] for x in tags if t.get(x)), "")  # noqa: E731
        year_m = re.search(r"\d{4}", first("PY", "Y1", "DA"))
        affs = t.get("AD", [])
        records.append(
            Record(
                title=first("TI", "T1"),
                authors=t.get("AU", []) or t.get("A1", []),
                year=int(year_m.group(0)) if year_m else None,
                source=first("T2", "JO", "JF", "JA", "SO"),
                issn=first("SN"),
                volume=first("VL"),
                first_page=first("SP"),
                doi=first("DO"),
                abstract=first("AB", "N2"),
                doc_type=first("TY"),
                affiliations=affs,
                countries=countries_from_affiliations(affs),
                keywords=[k for kw in t.get("KW", []) for k in re.split(r";\s*", kw) if k],
                language=first("LA"),
                origin="ris",
                origin_id=first("ID", "AN"),
            )
        )
    return Corpus(records)


def write_ris(corpus: Corpus, path: str | Path) -> None:
    """Write RIS, e.g. to load the corpus into Rayyan, Zotero or ASReview for screening."""
    lines = []
    for r in corpus:
        lines.append(f"TY  - {_TYPE_OUT.get(r.doc_type.lower(), 'JOUR')}")
        lines.append(f"ID  - {r.id}")
        lines.append(f"TI  - {r.title}")
        lines += [f"AU  - {a}" for a in r.authors]
        if r.year:
            lines.append(f"PY  - {r.year}")
        if r.source:
            lines.append(f"T2  - {r.source}")
        if r.doi:
            lines.append(f"DO  - {r.doi}")
        if r.abstract:
            lines.append(f"AB  - {r.abstract}")
        lines += [f"KW  - {k}" for k in r.keywords]
        lines.append("ER  - ")
        lines.append("")
    Path(path).write_text("\n".join(lines), encoding="utf-8")
