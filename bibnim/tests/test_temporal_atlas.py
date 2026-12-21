"""Bursts, cluster quality, LLR labels, the atlas and project runs."""

import json
import re

import pytest

from bibnim import Corpus, Record, networks, prepare
from bibnim.analysis import analyze
from bibnim.project import init_project, run_project
from bibnim.temporal import bursts, llr_labels, modularity, publication_year, silhouette


@pytest.fixture(scope="module")
def corpus(demo_dir, tmp_path_factory):
    return prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt", demo_dir / "openalex.jsonl"],
                   tmp_path_factory.mktemp("prep"))


def test_keyword_bursts_find_planted_topics(corpus):
    b = bursts(corpus, "keywords")
    found = dict(zip(b["label"], b["begin"]))
    assert "digitalization" in found and found["digitalization"] >= 2021
    assert "artificial intelligence" in found


def test_burst_on_simple_series():
    recs = [Record(title=f"t{i}", year=2000 + i % 10, keywords=["base"]) for i in range(100)]
    recs += [Record(title=f"h{i}", year=2008, keywords=["hot", "base"]) for i in range(12)]
    b = bursts(Corpus(recs), "keywords", min_count=3)
    row = b[b["item"] == "hot"].iloc[0]
    assert row["begin"] == 2008 and row["end"] == 2008 and row["strength"] > 0


def test_cluster_quality_and_labels(corpus):
    bc = networks.coupling(corpus, min_shared=2)
    networks.cluster(bc)
    per, mean = silhouette(bc)
    assert 0.5 < mean <= 1 and len(per) == 3
    assert 0.3 < modularity(bc) < 1
    labels = llr_labels({1: ["family firms export performance", "family firms socioemotional wealth"] * 3,
                         2: ["absorptive capacity innovation", "absorptive capacity knowledge transfer"] * 3})
    assert labels[1][0] in ("family firms", "family") and "absorptive capacity" in labels[2]


def test_publication_year():
    assert publication_year("PORTER M, 1990, V68, P79") == 1990
    assert publication_year("10.1/x", "Porter M (1990)") == 1990
    assert publication_year("10.1/x") is None


def test_atlas(corpus, tmp_path):
    analyze(corpus, tmp_path / "a", title="Demo atlas")
    html = (tmp_path / "a" / "atlas.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'id="bn-data">(.*?)</script>', html, re.S).group(1))
    assert data["title"] == "Demo atlas" and len(data["fronts"]) == 3 and len(data["strata"]["lanes"]) == 3
    assert data["bursts"]["keywords"] and data["narrative"]["bursts"].startswith(str(len(data["bursts"]["keywords"])))
    assert "Ziaul Haque Munim" in html and "@font-face" in html
    for f in ["knowledge_base_timeline", "bursts_keywords", "bursts_references"]:
        assert (tmp_path / "a" / "figures" / f"{f}.png").exists()


def test_project_init_and_run(demo_dir, tmp_path):
    import shutil

    p = init_project(tmp_path / "review", "Demo review")
    for f in ("scopus.csv", "savedrecs.txt"):
        shutil.copy(demo_dir / f, p / "data" / f)
    (p / "data" / "notes.xlsx").write_bytes(b"not an export")
    res = run_project(p)
    assert (p / "results" / "analysis" / "atlas.html").exists() and res["summary"] is not None
    # a decision made after the first run is kept on the second run
    import pandas as pd
    pairs = pd.read_csv(p / "results" / "prepared" / "review_pairs.csv", dtype=str, keep_default_na=False)
    if len(pairs):
        pairs.loc[0, "decision"] = "same"
        pairs.to_csv(p / "results" / "prepared" / "review_pairs.csv", index=False)
        n1 = len(Corpus.load(p / "results" / "prepared" / "corpus.jsonl"))
        run_project(p)
        assert len(Corpus.load(p / "results" / "prepared" / "corpus.jsonl")) == n1 - 1
