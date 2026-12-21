"""End-to-end tests on the synthetic three-database demo dataset (examples/make_demo_data.py)."""

import json
import random

import pandas as pd

from bibnim import Review, prepare, read_file
from bibnim.analysis import analyze, integrate
from bibnim.dedup import apply_review_decisions
from bibnim.hybrid import load_coding_sheet, theory_landscape


def test_prepare_recovers_unique_works(demo_dir, tmp_path):
    truth = json.loads((demo_dir / "TRUTH.json").read_text())
    c = prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt", demo_dir / "openalex.jsonl"], tmp_path / "p")
    assert len(c) == truth["unique_works"]
    for f in ["corpus.jsonl", "corpus.csv", "duplicates.csv", "review_pairs.csv", "cleaning_audit.csv",
              "synonym_suggestions.csv", "quality_report.md"]:
        assert (tmp_path / "p" / f).exists()
    # references from Scopus (no DOI), WoS (DOI) and OpenAlex (W ids) end up on shared keys
    refs = {k for r in c for k in r.references}
    assert not any(k.startswith("W") and k[1:].isdigit() for k in refs)
    assert len(refs) <= 42 + truth["unique_works"]
    # one journal name per journal, WoS capitals gone
    assert len({r.source for r in c}) == 6 and not any(r.source.isupper() for r in c)
    # review pairs only reference records that exist in the merged corpus
    rp = pd.read_csv(tmp_path / "p" / "review_pairs.csv")
    ids = {r.id for r in c}
    assert set(rp["id_a"]) <= ids and set(rp["id_b"]) <= ids


def test_apply_review(demo_dir, tmp_path):
    c = prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt"], tmp_path / "p")
    rp = pd.read_csv(tmp_path / "p" / "review_pairs.csv", dtype=str, keep_default_na=False)
    if len(rp):
        rp.loc[0, "decision"] = "same"
        rp.to_csv(tmp_path / "p" / "review_pairs.csv", index=False)
        c2, n = apply_review_decisions(c, tmp_path / "p" / "review_pairs.csv")
        assert n == 1 and len(c2) == len(c) - 1


def test_analysis_and_hybrid(demo_dir, tmp_path):
    c = prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt", demo_dir / "openalex.jsonl"], tmp_path / "p")
    res = analyze(c, tmp_path / "a")
    # the three synthetic research streams are recovered by both coupling and co-citation
    assert len(res["clusters"]) == 3
    xt = res["crosstab"]
    assert (xt.max(axis=1) / xt.sum(axis=1) > 0.6).all()  # each front draws mainly on one knowledge base
    assert set(res["emerging"]["keyword"]) >= {"artificial intelligence", "digitalization"}
    assert (tmp_path / "a" / "coding_sheet.xlsx").exists() and (tmp_path / "a" / "README.md").exists()

    sheets = pd.read_excel(tmp_path / "a" / "coding_sheet.xlsx", sheet_name=None)
    with pd.ExcelWriter(tmp_path / "coded.xlsx") as xw:
        for name, s in sheets.items():
            if name.startswith("Cluster"):
                s["theories"] = "institutional theory" if name.endswith("1") else "resource-based view"
                s.loc[s.index[:2], "theories"] = "institutional theory; resource-based view"
            s.to_excel(xw, sheet_name=name, index=False)
    integrate(c, tmp_path / "coded.xlsx", tmp_path / "wb.md")
    land = theory_landscape(load_coding_sheet(tmp_path / "coded.xlsx"))
    assert bool(land.set_index("theory").loc["resource-based view", "cross_cluster"])
    assert "Integrative analysis" in (tmp_path / "wb.md").read_text()


def test_review_prisma(demo_dir, tmp_path):
    rv = Review("t")
    rv.add_source("Scopus", read_file(demo_dir / "scopus.csv"))
    rv.add_source("WoS", read_file(demo_dir / "savedrecs.txt"))
    rv.deduplicate()
    rv.apply_criteria(years=(2010, 2025))
    sheet = rv.export_screening(tmp_path / "ta.csv")
    rng = random.Random(0)
    sheet["decision"] = [rng.choice(["include", "exclude"]) for _ in range(len(sheet))]
    sheet.to_csv(tmp_path / "ta.csv", index=False)
    rv.import_screening(tmp_path / "ta.csv")
    ft = rv.export_screening(tmp_path / "ft.csv", stage="full_text")
    ft["decision"] = "include"
    ft.loc[ft.index[:3], ["decision", "reason"]] = ["exclude", "Off topic"]
    ft.to_csv(tmp_path / "ft.csv", index=False)
    rv.import_screening(tmp_path / "ft.csv", stage="full_text")
    p = rv.prisma_counts()
    assert p["identified"] - p["duplicates_removed"] - sum(p["removed_other"].values()) == p["screened"]
    assert p["screened"] - p["screen_excluded"] == p["sought"]
    assert p["assessed"] - sum(p["fulltext_excluded"].values()) == p["included"] == len(rv.included())
    rv.plot_prisma(tmp_path / "prisma.png")
    rv.save(tmp_path / "proj")
    assert Review.load(tmp_path / "proj").prisma_counts() == p


def test_analysis_with_missing_years(demo_dir, tmp_path):
    c = prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt"], tmp_path / "p")
    for r in c.records[::7]:
        r.year = None  # e.g. WoS early-access records
    res = analyze(c, tmp_path / "a")
    assert (tmp_path / "a" / "networks" / "coupling.gexf").exists() and len(res["clusters"]) >= 1
