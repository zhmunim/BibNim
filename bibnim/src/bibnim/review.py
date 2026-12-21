"""Systematic literature review workflow with PRISMA 2020 bookkeeping.

Typical use::

    rv = Review("my-review")
    rv.add_source("Scopus", read_file("scopus.csv"))
    rv.add_source("Web of Science", read_file("wos.txt"))
    rv.deduplicate()
    rv.apply_criteria(years=(2010, 2025), languages=["English"])
    rv.export_screening("ta_sheet.csv", stage="title_abstract")
    # ... reviewers fill in the 'decision' column (include / exclude / maybe) ...
    rv.import_screening("ta_sheet.csv", stage="title_abstract")
    rv.export_screening("ft_sheet.csv", stage="full_text")
    rv.import_screening("ft_sheet.csv", stage="full_text")
    rv.plot_prisma("prisma.png")
    included = rv.included()
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from .dedup import deduplicate
from .models import Corpus, Record

STAGES = ("title_abstract", "full_text")
INCLUDE = {"include", "included", "yes", "y", "1", "i"}
EXCLUDE = {"exclude", "excluded", "no", "n", "0", "e"}
NOT_RETRIEVED = {"not_retrieved", "not retrieved", "nr", "unavailable"}


def _norm_decision(value) -> str:
    v = str(value).strip().lower() if value is not None and not pd.isna(value) else ""
    if v in INCLUDE:
        return "include"
    if v in EXCLUDE:
        return "exclude"
    if v in NOT_RETRIEVED:
        return "not_retrieved"
    if v in {"maybe", "m", "?", "unsure"}:
        return "maybe"
    return ""


class Review:
    def __init__(self, name: str = "review") -> None:
        self.name = name
        self.sources: dict[str, int] = {}
        self.registers: dict[str, int] = {}
        self.corpus = Corpus()
        self.duplicates_removed = 0
        self.duplicate_log = pd.DataFrame()
        self.removed_other: Counter = Counter()  # reason -> n (before screening)
        self.excluded_ids: set[str] = set()  # removed before screening by criteria
        self.decisions: dict[str, dict[str, dict]] = {s: {} for s in STAGES}

    # --- identification -------------------------------------------------------
    def add_source(self, name: str, corpus: Corpus, register: bool = False) -> None:
        """Add records retrieved from a database (or a trial register if register=True)."""
        target = self.registers if register else self.sources
        target[name] = target.get(name, 0) + len(corpus)
        self.corpus = self.corpus + corpus  # re-numbers ids across sources

    def deduplicate(self, title_threshold: float = 95.0, review_path: str | Path | None = None,
                    policy: dict | None = None) -> pd.DataFrame:
        before = len(self.corpus)
        self.corpus, log = deduplicate(self.corpus, title_threshold=title_threshold,
                                       review_path=review_path, policy=policy)
        self.duplicates_removed += before - len(self.corpus)
        self.duplicate_log = pd.concat([self.duplicate_log, log], ignore_index=True)
        return log

    def apply_criteria(
        self,
        years: tuple[int, int] | None = None,
        languages: list[str] | None = None,
        doc_types: list[str] | None = None,
        require_abstract: bool = False,
    ) -> Counter:
        """Remove records that fail formal eligibility criteria before screening."""
        removed: Counter = Counter()
        langs = {x.lower() for x in languages or []}
        types = {x.lower() for x in doc_types or []}
        for r in self.corpus:
            if r.id in self.excluded_ids:
                continue
            reason = None
            if years and (r.year is None or not years[0] <= r.year <= years[1]):
                reason = f"Outside {years[0]}-{years[1]}"
            elif langs and r.language and r.language.lower() not in langs and r.language.lower()[:2] not in langs:
                reason = "Language"
            elif types and r.doc_type.lower() not in types:
                reason = "Document type"
            elif require_abstract and not r.abstract:
                reason = "No abstract"
            if reason:
                self.excluded_ids.add(r.id)
                removed[reason] += 1
        self.removed_other.update(removed)
        return removed

    # --- screening -------------------------------------------------------------
    def _eligible_for(self, stage: str) -> list[Record]:
        pool = [r for r in self.corpus if r.id not in self.excluded_ids]
        if stage == "title_abstract":
            return pool
        ta = self.decisions["title_abstract"]
        return [r for r in pool if ta.get(r.id, {}).get("decision") in ("include", "maybe")]

    def export_screening(self, path: str | Path, stage: str = "title_abstract") -> pd.DataFrame:
        """Write a screening sheet (CSV or XLSX). Reviewers fill 'decision' and 'reason'."""
        if stage not in STAGES:
            raise ValueError(f"stage must be one of {STAGES}")
        rows = []
        for r in self._eligible_for(stage):
            prev = self.decisions[stage].get(r.id, {})
            rows.append({
                "id": r.id, "title": r.title, "authors": "; ".join(r.authors[:5]),
                "year": r.year, "source": r.source, "doi": r.doi,
                "abstract": r.abstract, "keywords": "; ".join(r.keywords),
                "decision": prev.get("decision", ""), "reason": prev.get("reason", ""),
                "reviewer": prev.get("reviewer", ""), "notes": "",
            })
        df = pd.DataFrame(rows)
        path = Path(path)
        df.to_excel(path, index=False) if path.suffix == ".xlsx" else df.to_csv(path, index=False)
        return df

    def import_screening(self, path: str | Path, stage: str = "title_abstract") -> Counter:
        """Read a completed screening sheet. Accepts include/exclude/maybe/not_retrieved (and y/n)."""
        path = Path(path)
        df = pd.read_excel(path) if path.suffix == ".xlsx" else pd.read_csv(path, dtype=str, keep_default_na=False)
        counts: Counter = Counter()
        for row in df.to_dict(orient="records"):
            d = _norm_decision(row.get("decision"))
            if not d:
                continue
            self.decisions[stage][str(row["id"])] = {
                "decision": d, "reason": str(row.get("reason", "") or "").strip(),
                "reviewer": str(row.get("reviewer", "") or "").strip(),
            }
            counts[d] += 1
        return counts

    def included(self) -> Corpus:
        """Studies included after full-text screening (or after title/abstract if no full-text stage yet)."""
        stage = "full_text" if self.decisions["full_text"] else "title_abstract"
        ids = {i for i, d in self.decisions[stage].items() if d["decision"] == "include"}
        return self.corpus.filter(lambda r: r.id in ids)

    def pending(self, stage: str = "title_abstract") -> Corpus:
        done = {i for i, d in self.decisions[stage].items() if d["decision"] in ("include", "exclude", "not_retrieved")}
        ids = {r.id for r in self._eligible_for(stage)} - done
        return self.corpus.filter(lambda r: r.id in ids)

    # --- PRISMA ----------------------------------------------------------------
    def prisma_counts(self) -> dict:
        ta = self.decisions["title_abstract"]
        ft = self.decisions["full_text"]
        screened = len([r for r in self.corpus if r.id not in self.excluded_ids])
        ta_excluded = sum(d["decision"] == "exclude" for d in ta.values())
        sought = screened - ta_excluded
        not_retrieved = sum(d["decision"] == "not_retrieved" for d in ft.values())
        assessed = sought - not_retrieved
        ft_reasons = Counter(d["reason"] or "Not specified" for d in ft.values() if d["decision"] == "exclude")
        included = sum(d["decision"] == "include" for d in ft.values())
        return {
            "databases": dict(self.sources),
            "registers": dict(self.registers),
            "identified": sum(self.sources.values()) + sum(self.registers.values()),
            "duplicates_removed": self.duplicates_removed,
            "removed_other": dict(self.removed_other),
            "screened": screened,
            "screen_excluded": ta_excluded,
            "screen_pending": screened - len(ta),
            "sought": sought,
            "not_retrieved": not_retrieved,
            "assessed": assessed,
            "fulltext_excluded": dict(ft_reasons),
            "included": included,
        }

    def plot_prisma(self, path: str | Path | None = None):
        from .prisma import plot_prisma

        return plot_prisma(self.prisma_counts(), path)

    # --- persistence ------------------------------------------------------------
    def save(self, folder: str | Path) -> None:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.corpus.save(folder / "corpus.jsonl")
        self.duplicate_log.to_csv(folder / "duplicates.csv", index=False)
        state = {
            "name": self.name, "sources": self.sources, "registers": self.registers,
            "duplicates_removed": self.duplicates_removed, "removed_other": dict(self.removed_other),
            "excluded_ids": sorted(self.excluded_ids), "decisions": self.decisions,
        }
        (folder / "review.json").write_text(json.dumps(state, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, folder: str | Path) -> "Review":
        folder = Path(folder)
        state = json.loads((folder / "review.json").read_text(encoding="utf-8"))
        rv = cls(state["name"])
        rv.corpus = Corpus.load(folder / "corpus.jsonl")
        rv.sources, rv.registers = state["sources"], state["registers"]
        rv.duplicates_removed = state["duplicates_removed"]
        rv.removed_other = Counter(state["removed_other"])
        rv.excluded_ids = set(state["excluded_ids"])
        rv.decisions = state["decisions"]
        dup = folder / "duplicates.csv"
        if dup.exists() and dup.stat().st_size > 1:
            rv.duplicate_log = pd.read_csv(dup)
        return rv


def cohen_kappa(sheet_a: str | Path, sheet_b: str | Path) -> dict:
    """Inter-rater agreement between two reviewers' screening sheets (include vs not)."""
    read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)  # noqa: E731
    a, b = read(sheet_a), read(sheet_b)
    m = a[["id", "decision"]].merge(b[["id", "decision"]], on="id", suffixes=("_a", "_b"))
    m["a"] = m["decision_a"].map(_norm_decision).isin(["include", "maybe"])
    m["b"] = m["decision_b"].map(_norm_decision).isin(["include", "maybe"])
    m = m[(m["decision_a"].map(_norm_decision) != "") & (m["decision_b"].map(_norm_decision) != "")]
    n = len(m)
    if n == 0:
        return {"n": 0, "agreement": None, "kappa": None, "conflicts": []}
    po = (m["a"] == m["b"]).mean()
    pa, pb = m["a"].mean(), m["b"].mean()
    pe = pa * pb + (1 - pa) * (1 - pb)
    kappa = 1.0 if pe == 1 else (po - pe) / (1 - pe)
    return {"n": n, "agreement": round(float(po), 4), "kappa": round(float(kappa), 4),
            "conflicts": m.loc[m["a"] != m["b"], "id"].tolist()}
