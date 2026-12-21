"""OpenAlex (https://openalex.org): free, open, no API key required."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable

import requests

from ..countries import country_from_iso2
from ..models import Corpus, Record

API = "https://api.openalex.org/works"


def reconstruct_abstract(inverted: dict[str, list[int]] | None) -> str:
    if not inverted:
        return ""
    pos = {i: word for word, idxs in inverted.items() for i in idxs}
    return " ".join(pos[i] for i in sorted(pos))


def work_to_record(w: dict[str, Any]) -> Record:
    authorships = w.get("authorships") or []
    affs, countries = [], []
    for a in authorships:
        for inst in a.get("institutions") or []:
            name = inst.get("display_name")
            if name and name not in affs:
                affs.append(name)
        for c in a.get("countries") or []:
            name = country_from_iso2(c)
            if name not in countries:
                countries.append(name)
    loc = (w.get("primary_location") or {}).get("source") or {}
    topics = [t.get("display_name") for t in (w.get("topics") or []) if t.get("display_name")]
    return Record(
        title=w.get("display_name") or w.get("title") or "",
        authors=[(a.get("author") or {}).get("display_name", "") for a in authorships],
        year=w.get("publication_year"),
        source=loc.get("display_name") or "",
        issn=loc.get("issn_l") or "",
        volume=str((w.get("biblio") or {}).get("volume") or ""),
        first_page=str((w.get("biblio") or {}).get("first_page") or ""),
        doi=w.get("doi") or "",
        abstract=reconstruct_abstract(w.get("abstract_inverted_index")),
        doc_type=w.get("type") or "",
        affiliations=affs,
        countries=countries,
        keywords=[k.get("display_name") for k in (w.get("keywords") or []) if k.get("display_name")],
        index_keywords=topics,
        references=[r.rsplit("/", 1)[-1] for r in (w.get("referenced_works") or [])],
        cited_by=w.get("cited_by_count") or 0,
        language=w.get("language") or "",
        origin="openalex",
        origin_id=(w.get("id") or "").rsplit("/", 1)[-1],
    )


def search_openalex(
    query: str | None = None,
    *,
    filters: dict[str, Any] | None = None,
    max_results: int = 1000,
    mailto: str | None = None,
    api_key: str | None = None,
    session: requests.Session | None = None,
    save_raw: str | Path | None = None,
) -> Corpus:
    """Search OpenAlex works and return a Corpus.

    query      Full-text search over titles, abstracts and full text, e.g. '"systematic review" AND bibliometrics'.
    filters    OpenAlex filters, e.g. {"from_publication_date": "2015-01-01", "type": "article"}.
    mailto     Your email: puts requests in OpenAlex's faster "polite pool".
    save_raw   Optional .jsonl path to keep the raw API responses (good for reproducibility).
    """
    s = session or requests.Session()
    params: dict[str, Any] = {"per-page": 200, "cursor": "*"}
    if query:
        params["search"] = query
    if filters:
        params["filter"] = ",".join(f"{k}:{v}" for k, v in filters.items())
    if mailto:
        params["mailto"] = mailto
    if api_key:
        params["api_key"] = api_key

    works: list[dict] = []
    while len(works) < max_results:
        for attempt in range(5):
            resp = s.get(API, params=params, timeout=60)
            if resp.status_code == 429 or resp.status_code >= 500:
                time.sleep(2**attempt)
                continue
            resp.raise_for_status()
            break
        payload = resp.json()
        batch = payload.get("results", [])
        works.extend(batch)
        cursor = (payload.get("meta") or {}).get("next_cursor")
        if not batch or not cursor:
            break
        params["cursor"] = cursor
    works = works[:max_results]
    if save_raw:
        with Path(save_raw).open("w", encoding="utf-8") as fh:
            for w in works:
                fh.write(json.dumps(w) + "\n")
    return Corpus(work_to_record(w) for w in works)


def read_openalex_json(path: str | Path) -> Corpus:
    """Read saved OpenAlex works: a .jsonl of works, or a JSON API response / list of works."""
    text = Path(path).read_text(encoding="utf-8")
    works: Iterable[dict]
    if Path(path).suffix == ".jsonl":
        works = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
    else:
        data = json.loads(text)
        works = data.get("results", []) if isinstance(data, dict) else data
    return Corpus(work_to_record(w) for w in works)
