"""Interactive explorer, review widgets and static figures."""

import json
import re

import pandas as pd
import pytest

from bibnim import prepare
from bibnim.analysis import analyze
from bibnim.explorer import KINDS, build_explorer, explorer_payload


@pytest.fixture(scope="module")
def corpus(demo_dir, tmp_path_factory):
    return prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt", demo_dir / "openalex.jsonl"],
                   tmp_path_factory.mktemp("prep"))


@pytest.mark.parametrize("kind", KINDS)
def test_explorer_payload_and_html(corpus, kind, tmp_path):
    p = explorer_payload(corpus, kind)
    assert p["nodes"] and p["edges"]
    n = len(p["nodes"])
    assert all(0 <= a < n and 0 <= b < n and w >= 1 for a, b, w, _ in p["edges"])
    keys = {c["key"] for c in p["controls"]}
    assert {"minNode", "minEdge", "maxNodes", "resolution"} <= keys
    for c in p["controls"]:
        assert c["min"] <= c["value"] <= c["max"]
    html = build_explorer(corpus, kind, tmp_path / f"{kind}.html")
    assert "window.BibnimLibs" in html and "/*__DATA__*/" not in html
    data = re.search(r'<script type="application/json" id="bn-data">(.*?)</script>', html, re.S).group(1)
    assert json.loads(data)["kind"] == kind


def test_cocitation_labels_are_readable(corpus):
    p = explorer_payload(corpus, "cocitation")
    assert sum(re.fullmatch(r".+ \(\d{4}\)", n["label"]) is not None for n in p["nodes"]) > 0.8 * len(p["nodes"])


def test_analysis_outputs(corpus, tmp_path):
    res = analyze(corpus, tmp_path / "a")
    for f in ["network_coupling", "network_cocitation", "network_keywords", "network_keywords_by_year", "fronts_to_knowledge_bases"]:
        assert (tmp_path / "a" / "figures" / f"{f}.png").exists() and (tmp_path / "a" / "figures" / f"{f}.svg").exists()
    for k in KINDS:
        assert (tmp_path / "a" / "interactive" / f"{k}.html").exists()
    assert len(res["cluster_names"]["coupling"]) == 3
    assert not res["bridges"]["keywords"].empty
    assert (tmp_path / "a" / "tables" / "clusters_keywords.csv").exists()


def test_keyword_review_widget(tmp_path):
    pytest.importorskip("ipywidgets")
    from bibnim import Corpus, Record
    from bibnim.colab import KeywordReview

    c = Corpus([Record(keywords=["smes", "x"]), Record(keywords=["small and medium enterprises", "x"]),
                Record(keywords=["block chain"]), Record(keywords=["blockchain"])])
    c.save(tmp_path / "corpus.jsonl")
    pd.DataFrame([{"label": "smes", "replace by": "small and medium enterprises", "score": "acronym", "label_n": 1, "replace_by_n": 1, "approve": ""},
                  {"label": "block chain", "replace by": "blockchain", "score": 95, "label_n": 1, "replace_by_n": 1, "approve": ""},
                  {"label": "x", "replace by": "y", "score": 90, "label_n": 2, "replace_by_n": 1, "approve": ""}]
                 ).to_csv(tmp_path / "s.csv", index=False)
    r = KeywordReview(tmp_path / "s.csv", tmp_path / "corpus.jsonl", tmp_path / "th.csv")
    r.rows[0][0].value = "Accept"
    r.rows[1][0].value = "Accept"
    r.rows[1][1].value = "Blockchain technology"  # edited target
    r.rows[2][0].value = "Reject"
    r.extra.value = "x => cross-cutting theme"
    r.apply()
    out = Corpus.load(tmp_path / "corpus.jsonl")
    kws = {k for rec in out for k in rec.keywords}
    assert "small and medium enterprises" in kws and "smes" not in kws
    assert "blockchain technology" in kws and "block chain" not in kws
    assert "cross-cutting theme" in kws and "y" not in kws
    dec = pd.read_csv(tmp_path / "keyword_decisions.csv")
    assert set(dec["decision"]) == {"accept", "reject", "own"}


def test_duplicate_review_widget(demo_dir, tmp_path):
    pytest.importorskip("ipywidgets")
    from bibnim.colab import DuplicateReview

    c = prepare([demo_dir / "scopus.csv", demo_dir / "savedrecs.txt"], tmp_path / "p")
    r = DuplicateReview(tmp_path / "p" / "review_pairs.csv", tmp_path / "p" / "corpus.jsonl")
    if not r.choices:
        pytest.skip("no uncertain pairs in the demo")
    r.choices[0].value = "Same paper"
    assert r.apply() == 1
    assert len(c) - 1 == len(__import__("bibnim").Corpus.load(tmp_path / "p" / "corpus.jsonl"))
