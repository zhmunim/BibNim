"""Cited-reference parsing and matching across databases.

Scopus, Web of Science and OpenAlex describe the same cited work in different ways:

    Scopus  Aria, M., Cuccurullo, C., bibliometrix: An R-tool ... (2017) Journal of Informetrics, 11 (4), pp. 959-975.
    WoS     Aria M, 2017, J INFORMETR, V11, P959, DOI 10.1016/j.joi.2017.08.007
    OpenAlex  W2755950973

Without a common key, co-citation analysis on merged data splits one work into several nodes.
Every reference is reduced to one key: its DOI when available, otherwise
'SURNAME I, YEAR, V<volume>, P<first page>' (the WoS convention).
"""

from __future__ import annotations

import re
import unicodedata

from .models import Record, author_key, normalize_doi

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s,;\]]+", re.I)
_YEAR_PAREN = re.compile(r"\((1[89]\d\d|20\d\d)\)")
_YEAR_ANY = re.compile(r"\b(1[89]\d\d|20\d\d)\b")


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _clean_doi(m: re.Match | None) -> str:
    return normalize_doi(m.group(0).rstrip(".)")) if m else ""


def make_key(surname: str, initial: str, year, volume: str = "", page: str = "", doi: str = "") -> str:
    if doi:
        return normalize_doi(doi)
    surname = _ascii(surname).upper().replace("-", " ").strip()
    if surname and year and volume and page:
        return f"{surname} {initial.upper()[:1]}, {year}, V{volume}, P{page}".replace("  ", " ")
    return ""


def parse_wos_reference(ref: str) -> dict:
    parts = [p.strip() for p in ref.split(",")]
    out = {"surname": "", "initial": "", "year": "", "volume": "", "page": "", "doi": _clean_doi(DOI_RE.search(ref))}
    if parts:
        au = parts[0].replace("[Anonymous]", "").strip().split()
        if au:
            out["surname"] = " ".join(au[:-1]) if len(au) > 1 and au[-1].isupper() and len(au[-1]) <= 3 else " ".join(au)
            out["initial"] = au[-1][:1] if len(au) > 1 else ""
    for p in parts[1:]:
        if not out["year"] and re.fullmatch(r"1[89]\d\d|20\d\d", p):
            out["year"] = p
        elif re.fullmatch(r"V\d+[A-Z]?", p):
            out["volume"] = p[1:]
        elif re.fullmatch(r"P[A-Z]?\d+", p):
            out["page"] = re.sub(r"^P", "", p)
        elif re.fullmatch(r"ARTN [A-Z]?\d+", p):
            out["page"] = p.split()[1]
    return out


def parse_scopus_reference(ref: str) -> dict:
    out = {"surname": "", "initial": "", "year": "", "volume": "", "page": "", "doi": _clean_doi(DOI_RE.search(ref))}
    m = re.match(r"^\s*([^,]+?),\s*([A-Z])[.\s]", ref)  # 'Aria, M., ...' (classic)
    m2 = re.match(r"^\s*([^,]+?)\s+([A-Z])\.[A-Z.\-\s]*,", ref)  # 'Aria M., ...' (2023+ exports)
    if m2 and (not m or len(m2.group(1)) < len(m.group(1))):
        out["surname"], out["initial"] = m2.group(1), m2.group(2)
    elif m:
        out["surname"], out["initial"] = m.group(1), m.group(2)
    y = _YEAR_PAREN.search(ref) or _YEAR_ANY.search(ref)
    out["year"] = y.group(1) if y else ""
    vp = re.search(r"\b(\d+)\s*(?:\([^)]*\))?\s*,\s*(?:\d+\s*,\s*)?(?:pp?\.\s*|art\.\s*no\.\s*)([A-Za-z]?\d+)", ref)
    if vp:
        out["volume"], out["page"] = vp.group(1), vp.group(2)
    return out


def reference_key_and_alias(ref: str, fmt: str) -> tuple[str, str]:
    """(canonical key, alternative author-year-volume-page key or '').

    The alias lets a Scopus reference without DOI be matched to the same work cited with a
    DOI in Web of Science."""
    ref = ref.strip()
    if not ref:
        return "", ""
    if fmt == "openalex":
        return ref, ""  # W-id; see resolve_openalex_references() to turn these into DOIs
    d = DOI_RE.search(ref)
    if d and fmt not in ("scopus", "wos"):
        return _clean_doi(d), ""
    p = parse_wos_reference(ref) if fmt == "wos" else parse_scopus_reference(ref)
    composite = make_key(p["surname"], p["initial"], p["year"], p["volume"], p["page"])
    if p["doi"]:
        return p["doi"], composite
    return composite or re.sub(r"\s+", " ", ref).upper(), ""


def reference_key(ref: str, fmt: str) -> str:
    """Canonical key of one cited reference. fmt: 'scopus' | 'wos' | 'openalex' | other."""
    return reference_key_and_alias(ref, fmt)[0]


def parse_references(refs: list[str], fmt: str) -> tuple[list[str], dict[str, str]]:
    """Keys for a record's reference list plus the alias table to store on the record."""
    keys, aliases = [], {}
    for ref in refs:
        k, alias = reference_key_and_alias(ref, fmt)
        if k and k not in keys:
            keys.append(k)
        if alias:
            aliases[alias] = k
    return keys, aliases


def record_keys(r: Record) -> set[str]:
    """All keys under which other documents' reference lists can point to record `r`."""
    keys = set()
    if r.doi:
        keys.add(r.doi)
    for db, rid in r.source_ids.items():
        if db == "openalex" and rid:
            keys.add(rid)
    if r.origin == "openalex" and r.origin_id:
        keys.add(r.origin_id)
    if r.authors and r.year and r.volume and r.first_page:
        surname, _, initial = author_key(r.authors[0]).rpartition(" ")
        k = make_key(surname or initial, initial if surname else "", r.year, r.volume, r.first_page)
        if k:
            keys.add(k)
    return keys


def unify_reference_keys(corpus) -> int:
    """Rewrite references that point to a corpus record (by any of its keys) to that record's
    preferred key (DOI if it has one), so the same work has one node in every network.
    Returns the number of references rewritten."""
    preferred = {}
    for r in corpus:  # aliases learnt from reference lists (author-year-vol-page -> DOI)
        preferred.update(r.ref_aliases)
    for r in corpus:
        keys = record_keys(r)
        if not keys:
            continue
        best = r.doi or sorted(keys)[0]
        for k in keys:
            preferred[k] = best
    changed = 0
    for r in corpus:
        new = []
        for ref in r.references:
            k = preferred.get(ref, ref)
            changed += k != ref
            if k not in new:
                new.append(k)
        r.references = new
    return changed


def resolve_openalex_references(corpus, mailto: str | None = None, session=None, batch: int = 50) -> int:
    """Replace OpenAlex W-ids in reference lists with DOIs (needs internet), so that OpenAlex
    records can be co-cited / coupled together with Scopus and WoS records."""
    import requests

    s = session or requests.Session()
    wids = sorted({ref for r in corpus for ref in r.references if re.fullmatch(r"W\d+", ref)})
    mapping: dict[str, str] = {}
    for i in range(0, len(wids), batch):
        chunk = wids[i : i + batch]
        params = {"filter": "openalex_id:" + "|".join(chunk), "per-page": batch,
                  "select": "id,doi,publication_year,biblio,authorships"}
        if mailto:
            params["mailto"] = mailto
        resp = s.get("https://api.openalex.org/works", params=params, timeout=60)
        resp.raise_for_status()
        for w in resp.json().get("results", []):
            wid = w["id"].rsplit("/", 1)[-1]
            if w.get("doi"):
                mapping[wid] = normalize_doi(w["doi"])
            else:
                au = (w.get("authorships") or [{}])[0].get("author", {}).get("display_name", "")
                surname, _, initial = author_key(au).rpartition(" ")
                b = w.get("biblio") or {}
                k = make_key(surname, initial, w.get("publication_year"), b.get("volume") or "", b.get("first_page") or "")
                if k:
                    mapping[wid] = k
    n = 0
    for r in corpus:
        new = []
        for ref in r.references:
            k = mapping.get(ref, ref)
            n += k != ref
            if k not in new:
                new.append(k)
        r.references = new
    return n
