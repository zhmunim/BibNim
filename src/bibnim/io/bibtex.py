"""Minimal, dependency-free BibTeX reader (handles Scopus/WoS/Zotero exports)."""

from __future__ import annotations

import re
from pathlib import Path

from ..countries import countries_from_affiliations
from ..models import Corpus, Record
from ..refs import parse_references

_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]*)\s*,", re.I)
_FIELD = re.compile(r"\s*([\w-]+)\s*=\s*", re.I)


def _read_value(text: str, i: int) -> tuple[str, int]:
    if text[i] == "{":
        depth, j = 0, i
        while j < len(text):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    return text[i + 1 : j], j + 1
            j += 1
        return text[i + 1 :], len(text)
    if text[i] == '"':
        j = i + 1
        while j < len(text) and not (text[j] == '"' and text[j - 1] != "\\"):
            j += 1
        return text[i + 1 : j], j + 1
    m = re.match(r"[^,}\s]+", text[i:])
    return (m.group(0), i + m.end()) if m else ("", i)


def parse_bibtex(text: str) -> list[dict[str, str]]:
    entries = []
    for m in _ENTRY.finditer(text):
        etype, key = m.group(1).lower(), m.group(2)
        if etype in ("comment", "preamble", "string"):
            continue
        i, fields = m.end(), {"ENTRYTYPE": etype, "ID": key}
        while i < len(text):
            fm = _FIELD.match(text, i)
            if not fm:
                break
            i = fm.end()
            val, i = _read_value(text, i)
            fields[fm.group(1).lower()] = re.sub(r"\s+", " ", val.replace("{", "").replace("}", "")).strip()
            while i < len(text) and text[i] in " \t\r\n,":
                i += 1
            if i < len(text) and text[i] == "}":
                break
        entries.append(fields)
    return entries


def _split(v: str) -> list[str]:
    return [x.strip() for x in re.split(r";", v) if x.strip()] if v else []


def read_bibtex(path: str | Path) -> Corpus:
    records = []
    for e in parse_bibtex(Path(path).read_text(encoding="utf-8-sig")):
        cited = e.get("times-cited") or ""
        note = re.search(r"Cited by:\s*(\d+)", e.get("note", ""))
        affs = _split(e.get("affiliations", "") or e.get("affiliation", ""))
        kw = e.get("author_keywords") or e.get("keywords", "")
        refs, aliases = parse_references(
            _split(e.get("references", "")) or [x for x in e.get("cited-references", "").split("\n") if x.strip()],
            "wos" if "cited-references" in e else "scopus")
        records.append(
            Record(
                title=e.get("title", ""),
                authors=[a.strip() for a in e.get("author", "").split(" and ") if a.strip()],
                year=int(e["year"][:4]) if e.get("year", "")[:4].isdigit() else None,
                source=e.get("journal") or e.get("booktitle", ""),
                issn=e.get("issn", ""),
                volume=e.get("volume", ""),
                first_page=re.split(r"[-–]", e.get("pages", ""))[0].strip(),
                doi=e.get("doi", ""),
                abstract=e.get("abstract", ""),
                doc_type=e.get("type") or e["ENTRYTYPE"],
                affiliations=affs,
                countries=countries_from_affiliations(affs),
                keywords=_split(kw) if ";" in kw else [k.strip() for k in kw.split(",") if k.strip()],
                references=refs,
                ref_aliases=aliases,
                cited_by=int(cited) if cited.isdigit() else (int(note.group(1)) if note else 0),
                language=e.get("language", ""),
                origin="bibtex",
                origin_id=e["ID"],
            )
        )
    return Corpus(records)
