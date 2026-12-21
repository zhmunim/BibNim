"""Unified data model shared by every importer and analysis module."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Iterable, Iterator

import pandas as pd

LIST_FIELDS = ("authors", "affiliations", "countries", "keywords", "index_keywords", "references")
DICT_FIELDS = ("source_ids", "citations_by_source", "provenance", "ref_aliases")


@dataclass
class Record:
    """One bibliographic record, independent of the database it came from."""

    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    source: str = ""  # journal / conference / book title
    issn: str = ""
    volume: str = ""
    first_page: str = ""
    doi: str = ""
    abstract: str = ""
    doc_type: str = ""
    affiliations: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)  # author keywords
    index_keywords: list[str] = field(default_factory=list)  # database-assigned terms
    references: list[str] = field(default_factory=list)  # cited works (DOIs or raw strings)
    cited_by: int = 0
    language: str = ""
    origin: str = ""  # database the record was imported from
    origin_id: str = ""  # identifier within that database
    id: str = ""  # stable internal id, assigned by Corpus
    # Filled when records from several databases are merged:
    source_ids: dict[str, str] = field(default_factory=dict)  # database -> its record id
    citations_by_source: dict[str, int] = field(default_factory=dict)  # database -> citation count
    provenance: dict[str, str] = field(default_factory=dict)  # field -> database the value came from
    ref_aliases: dict[str, str] = field(default_factory=dict)  # author-year-vol-page key -> DOI, learnt from references

    def __post_init__(self) -> None:
        self.doi = normalize_doi(self.doi)
        if self.origin and "+" not in self.origin:
            if self.origin_id and self.origin not in self.source_ids:
                self.source_ids[self.origin] = self.origin_id
            if self.origin not in self.citations_by_source:
                self.citations_by_source[self.origin] = self.cited_by


def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    doi = doi.strip().lower()
    doi = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", doi)
    doi = re.sub(r"^doi:\s*", "", doi)
    return doi.rstrip(".")


def author_key(name: str) -> str:
    """Normalize author names across databases to 'Surname I' (e.g. 'Smith J').

    Handles 'Smith, John', 'Smith J.', 'SMITH, J', 'John Smith' and 'J. Smith'.
    """
    name = re.sub(r"\s*\(\d+\)$", "", name).strip().strip(".")
    if not name:
        return ""
    if "," in name:
        surname, given = [p.strip() for p in name.split(",", 1)]
    else:
        parts = name.split()
        if len(parts) == 1:
            return parts[0].title()
        # 'Smith J' / 'Smith JA' (WoS AU / Scopus short form) vs 'John Smith'
        if len(parts) == 2 and re.fullmatch(r"[A-Z]{1,3}", parts[1].replace(".", "")):
            surname, given = parts[0], parts[1]
        else:  # 'John Smith', 'J. A. Smith'
            surname, given = parts[-1], parts[0]
    initial = re.sub(r"[^A-Za-zÀ-ÿ]", "", given)[:1].upper()
    surname = " ".join(w.capitalize() if w.isupper() or w.islower() else w for w in surname.split())
    return f"{surname} {initial}".strip()


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", title.lower())).strip()


class Corpus:
    """An ordered collection of records with helpers for conversion and persistence."""

    def __init__(self, records: Iterable[Record] = ()) -> None:
        self.records: list[Record] = []
        self.extend(records)

    def extend(self, records: Iterable[Record]) -> None:
        for rec in records:
            if not rec.id:
                rec.id = f"R{len(self.records) + 1:06d}"
            self.records.append(rec)

    def __len__(self) -> int:
        return len(self.records)

    def __iter__(self) -> Iterator[Record]:
        return iter(self.records)

    def __getitem__(self, i: int) -> Record:
        return self.records[i]

    def __add__(self, other: "Corpus") -> "Corpus":
        merged = Corpus()
        for rec in [*self.records, *other.records]:
            merged.extend([Record(**{**asdict(rec), "id": ""})])
        return merged

    def __repr__(self) -> str:
        return f"<Corpus: {len(self)} records>"

    def filter(self, predicate) -> "Corpus":
        out = Corpus()
        out.records = [r for r in self.records if predicate(r)]
        return out

    def to_dataframe(self) -> pd.DataFrame:
        cols = [f.name for f in fields(Record)]
        return pd.DataFrame([asdict(r) for r in self.records], columns=cols)

    @classmethod
    def from_dataframe(cls, df: pd.DataFrame) -> "Corpus":
        names = {f.name for f in fields(Record)}
        recs = []
        for row in df.to_dict(orient="records"):
            data = {k: v for k, v in row.items() if k in names}
            for k in LIST_FIELDS:
                v = data.get(k)
                if isinstance(v, str):
                    data[k] = json.loads(v) if v.startswith("[") else [s for s in v.split("; ") if s]
                elif not isinstance(v, list):
                    data[k] = []
            for k in DICT_FIELDS:
                v = data.get(k)
                data[k] = json.loads(v) if isinstance(v, str) and v.startswith("{") else (v if isinstance(v, dict) else {})
            v = data.get("year")
            data["year"] = None if v is None or pd.isna(v) or v == "" else int(v)
            v = data.get("cited_by")
            data["cited_by"] = 0 if v is None or v == "" or pd.isna(v) else int(v)
            for k, v in list(data.items()):
                if k in LIST_FIELDS or k in DICT_FIELDS or k in ("year", "cited_by"):
                    continue
                if v is None or (isinstance(v, float) and pd.isna(v)):
                    data[k] = ""
                elif isinstance(v, float) and v.is_integer():
                    data[k] = str(int(v))
                else:
                    data[k] = str(v)
            recs.append(Record(**data))
        corpus = cls()
        corpus.records = recs
        return corpus

    # --- persistence -------------------------------------------------------
    def save(self, path: str | Path) -> None:
        """Save to .jsonl (lossless) or .csv (list fields joined with '; ')."""
        path = Path(path)
        if path.suffix == ".jsonl":
            with path.open("w", encoding="utf-8") as fh:
                for r in self.records:
                    fh.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")
        elif path.suffix == ".csv":
            df = self.to_dataframe()
            for k in LIST_FIELDS:
                df[k] = df[k].map(lambda xs: "; ".join(xs))
            for k in DICT_FIELDS:
                df[k] = df[k].map(lambda d: json.dumps(d, ensure_ascii=False))
            df.to_csv(path, index=False)
        else:
            raise ValueError("Use a .jsonl or .csv file name")

    @classmethod
    def load(cls, path: str | Path) -> "Corpus":
        path = Path(path)
        if path.suffix == ".jsonl":
            with path.open(encoding="utf-8") as fh:
                recs = [Record(**json.loads(line)) for line in fh if line.strip()]
            c = cls()
            c.records = recs
            return c
        if path.suffix == ".csv":
            return cls.from_dataframe(pd.read_csv(path, keep_default_na=False, na_values=[""]))
        raise ValueError("Use a .jsonl or .csv file name")
