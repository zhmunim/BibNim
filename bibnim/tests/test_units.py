
import pytest

from bibnim import Corpus, Record
from bibnim.clean import (clean_corpus, harmonize_authors, harmonize_keywords, harmonize_sources,
                               keyword_key, standardize_author, strip_copyright, suggest_synonyms)
from bibnim.countries import country_from_affiliation
from bibnim.dedup import deduplicate, merge_records
from bibnim.io import read_bibtex, read_file, read_ris
from bibnim.io.openalex import reconstruct_abstract, search_openalex
from bibnim.metrics import h_index, local_citations
from bibnim.models import author_key, normalize_doi
from bibnim.refs import parse_scopus_reference, parse_wos_reference, reference_key, unify_reference_keys


# --- model ----------------------------------------------------------------------
@pytest.mark.parametrize("name", ["Smith, John", "Smith J.", "SMITH, J", "John Smith", "J. Smith", "Smith JA",
                                  "Smith, John (57190000000)"])
def test_author_key(name):
    assert author_key(name) == "Smith J"


def test_normalize_doi():
    assert normalize_doi("https://doi.org/10.1016/J.IBUSREV.2017.02.007") == "10.1016/j.ibusrev.2017.02.007"
    assert normalize_doi("doi: 10.1/ABC.") == "10.1/abc"


@pytest.mark.parametrize("suffix", [".jsonl", ".csv"])
def test_roundtrip(tmp_path, suffix):
    c = Corpus([Record(title="A", authors=["X, Y"], year=2020, doi="10.1/a", keywords=["k1", "k2"],
                       volume="12", origin="scopus", origin_id="e1", cited_by=4)])
    c.save(tmp_path / f"c{suffix}")
    d = Corpus.load(tmp_path / f"c{suffix}")
    assert d[0].keywords == ["k1", "k2"] and d[0].year == 2020 and d[0].volume == "12"
    assert d[0].citations_by_source == {"scopus": 4} and d[0].source_ids == {"scopus": "e1"}


def test_h_index():
    assert h_index([10, 8, 5, 4, 3]) == 4
    assert h_index([]) == 0


# --- references ----------------------------------------------------------------
SCOPUS_REF = ("Aria, M., Cuccurullo, C., bibliometrix: An R-tool for comprehensive science mapping analysis "
              "(2017) Journal of Informetrics, 11 (4), pp. 959-975.")
SCOPUS_REF_NEW = ("Aria M., Cuccurullo C., bibliometrix: An R-tool for comprehensive science mapping analysis, "
                  "Journal of Informetrics, 11, 4, pp. 959-975, (2017)")
WOS_REF = "Aria M, 2017, J INFORMETR, V11, P959, DOI 10.1016/j.joi.2017.08.007"
WOS_REF_NODOI = "Aria M, 2017, J INFORMETR, V11, P959"


def test_reference_formats_agree():
    keys = {reference_key(SCOPUS_REF, "scopus"), reference_key(SCOPUS_REF_NEW, "scopus"),
            reference_key(WOS_REF_NODOI, "wos")}
    assert keys == {"ARIA M, 2017, V11, P959"}
    assert reference_key(WOS_REF, "wos") == "10.1016/j.joi.2017.08.007"


def test_reference_parsers():
    p = parse_scopus_reference(SCOPUS_REF)
    assert (p["surname"], p["year"], p["volume"], p["page"]) == ("Aria", "2017", "11", "959")
    w = parse_wos_reference(WOS_REF)
    assert w["doi"] == "10.1016/j.joi.2017.08.007" and w["volume"] == "11"


def test_aliases_link_scopus_and_wos_references():
    a = Record(title="a", origin="scopus", references=[reference_key(SCOPUS_REF, "scopus")])
    from bibnim.refs import parse_references
    keys, aliases = parse_references([WOS_REF], "wos")
    b = Record(title="b", origin="wos", references=keys, ref_aliases=aliases)
    c = Corpus([a, b])
    unify_reference_keys(c)
    assert c[0].references == c[1].references == ["10.1016/j.joi.2017.08.007"]


# --- importers -----------------------------------------------------------------
SCOPUS_CSV = '''Authors,Author full names,Title,Year,Source title,Volume,Page start,Cited by,DOI,Affiliations,Abstract,Author Keywords,Index Keywords,References,Language of Original Document,Document Type,ISSN,EID
"Alon I.; Smith J.","Alon, Ilan (1); Smith, John (2)",Franchising in emerging markets,2021,Journal of Business Research,133,51,12,10.1016/J.JBUSRES.2021.04.067,"University of Agder, Kristiansand, Norway; Rutgers University, Newark, United States","We study franchising. © 2021 Elsevier Inc. All rights reserved.","franchising; emerging markets",FRANCHISE,"''' + SCOPUS_REF + '''",English,Article,01482963,2-s2.0-1
'''

WOS_TXT = """FN Clarivate Analytics Web of Science
VR 1.0
PT J
AU Alon, I
   Smith, J
AF Alon, Ilan
   Smith, John
TI Franchising in emerging markets
SO JOURNAL OF BUSINESS RESEARCH
DE franchising; emerging market
C1 [Alon, I] Univ Agder, Kristiansand, Norway.
   [Smith, J] Rutgers State Univ, Newark, NJ 07102 USA.
CR Aria M, 2017, J INFORMETR, V11, P959, DOI 10.1016/j.joi.2017.08.007
TC 10
PY 2021
VL 133
BP 51
DI 10.1016/j.jbusres.2021.04.067
UT WOS:000001
ER

EF
"""


def test_read_scopus(tmp_path):
    p = tmp_path / "scopus.csv"
    p.write_text(SCOPUS_CSV, encoding="utf-8")
    c = read_file(p)
    r = c[0]
    assert r.origin == "scopus" and r.doi == "10.1016/j.jbusres.2021.04.067"
    assert r.authors == ["Alon, Ilan", "Smith, John"]
    assert r.countries == ["Norway", "United States"]
    assert r.references == ["ARIA M, 2017, V11, P959"]
    assert r.cited_by == 12 and r.volume == "133"


def test_read_wos(tmp_path):
    p = tmp_path / "savedrecs.txt"
    p.write_text(WOS_TXT, encoding="utf-8")
    r = read_file(p)[0]
    assert r.origin == "wos" and r.countries == ["Norway", "United States"]
    assert r.references == ["10.1016/j.joi.2017.08.007"]
    assert r.ref_aliases == {"ARIA M, 2017, V11, P959": "10.1016/j.joi.2017.08.007"}


def test_read_ris_and_bibtex(tmp_path):
    (tmp_path / "a.ris").write_text("TY  - JOUR\nTI  - A title\nAU  - Doe, Jane\nPY  - 2019\nDO  - 10.1/x\nKW  - one\nKW  - two\nER  - \n")
    r = read_ris(tmp_path / "a.ris")[0]
    assert r.title == "A title" and r.year == 2019 and r.keywords == ["one", "two"]
    (tmp_path / "a.bib").write_text('@article{k1, title={A {Nested} title}, author={Doe, Jane and Roe, Rick},'
                                    ' year={2018}, journal={J X}, doi={10.1/Y}, note={Cited by: 7}}')
    b = read_bibtex(tmp_path / "a.bib")[0]
    assert b.title == "A Nested title" and b.authors == ["Doe, Jane", "Roe, Rick"] and b.cited_by == 7


def test_openalex_search_mocked():
    class Resp:
        status_code = 200
        def __init__(self, data): self.data = data
        def raise_for_status(self): pass
        def json(self): return self.data

    class Session:
        calls = 0
        def get(self, url, params, timeout):
            Session.calls += 1
            if params["cursor"] == "*":
                return Resp({"results": [{"id": "https://openalex.org/W1", "display_name": "T1", "publication_year": 2020,
                                          "doi": "https://doi.org/10.1/a", "authorships": [{"author": {"display_name": "Jane Doe"},
                                          "institutions": [], "countries": ["NO"]}],
                                          "abstract_inverted_index": {"Hello": [0], "world": [1]},
                                          "referenced_works": ["https://openalex.org/W9"]}], "meta": {"next_cursor": "abc"}})
            return Resp({"results": [], "meta": {"next_cursor": None}})

    c = search_openalex("x", session=Session())
    assert len(c) == 1 and c[0].abstract == "Hello world" and c[0].countries == ["Norway"]
    assert c[0].references == ["W9"] and c[0].origin_id == "W1"


def test_reconstruct_abstract():
    assert reconstruct_abstract({"b": [1], "a": [0, 2]}) == "a b a"


# --- cleaning ------------------------------------------------------------------
def test_strip_copyright():
    assert strip_copyright("We find X. © 2020 Elsevier Ltd. All rights reserved.") == "We find X."
    assert strip_copyright("We find X. (C) 2019 Elsevier Ltd. All rights reserved.") == "We find X."


def test_keyword_variants_merge():
    assert keyword_key("Internationalisation") == keyword_key("internationalization")
    assert keyword_key("family firms") == keyword_key("Family-Firm")
    assert keyword_key("behaviour") == keyword_key("behavior")
    assert keyword_key("analysis") == "analysis"
    c = Corpus([Record(keywords=["Family firms", "Internationalisation"]), Record(keywords=["family firm"]),
                Record(keywords=["family firms", "internationalization"])])
    harmonize_keywords(c)
    assert {k for r in c for k in r.keywords} == {"family firms", "internationalisation"} or \
        {k for r in c for k in r.keywords} == {"family firms", "internationalization"}


def test_thesaurus_and_synonyms():
    c = Corpus([Record(keywords=["sme", "smes"]), Record(keywords=["small and medium enterprises"]),
                Record(keywords=["small and medium enterprises", "sme"])])
    s = suggest_synonyms(c, min_occurrences=1)
    assert ("sme" in set(s["label"])) and "small and medium enterprises" in set(s["replace by"])
    harmonize_keywords(c, {"sme": "small and medium enterprises"})
    assert all(r.keywords == ["small and medium enterprises"] for r in c)


def test_sources_and_authors():
    c = Corpus([Record(source="INTERNATIONAL BUSINESS REVIEW", issn="0969-5931", authors=["SMITH, J"]),
                Record(source="International Business Review", issn="09695931", authors=["John Smith"]),
                Record(source="The International Business Review", authors=["Smith J."])])
    harmonize_sources(c)
    assert {r.source for r in c} == {"International Business Review"}
    harmonize_authors(c)
    assert {r.authors[0] for r in c} == {"Smith, John"}
    assert standardize_author("SMITH JA") == "Smith, J.A."


def test_ambiguous_authors_not_merged():
    c = Corpus([Record(authors=["Smith, John"]), Record(authors=["Smith, James"]), Record(authors=["Smith, J."])])
    harmonize_authors(c)
    assert c[2].authors == ["Smith, J."]  # could be either person: left alone


def test_country_parsing():
    assert country_from_affiliation("Rutgers State Univ, Newark, NJ 07102 USA.") == "United States"
    assert country_from_affiliation("Univ Leeds, Leeds, England.") == "United Kingdom"
    assert country_from_affiliation("Fudan Univ, Shanghai, Peoples R China") == "China"


def test_clean_corpus_audit():
    c = Corpus([Record(title="A <i>title</i>", abstract="Text. © 2020 Elsevier Ltd. All rights reserved.",
                       doc_type="Article; Early Access", language="eng")])
    audit = clean_corpus(c)
    assert c[0].title == "A title" and c[0].abstract == "Text." and c[0].doc_type == "article"
    assert c[0].language == "English" and len(audit) >= 3


# --- deduplication -------------------------------------------------------------
def _rec(**kw):
    base = dict(title="Franchising in emerging markets: a review", authors=["Alon, Ilan"], year=2021)
    base.update(kw)
    return Record(**base)


def test_dedup_by_doi_and_title():
    c = Corpus([_rec(doi="10.1/a", origin="scopus", cited_by=5, abstract="Scopus abstract"),
                _rec(doi="10.1/a", origin="wos", cited_by=3, title="FRANCHISING IN EMERGING MARKETS - A REVIEW"),
                _rec(origin="openalex", cited_by=9)])  # no DOI: matched on title + author + year
    clean, log = deduplicate(c)
    assert len(clean) == 1 and len(log) == 2
    r = clean[0]
    assert r.origin == "openalex+scopus+wos" and r.cited_by == 9
    assert r.citations_by_source == {"scopus": 5, "wos": 3, "openalex": 9}
    assert r.provenance["abstract"] == "scopus"


def test_dedup_keeps_different_dois_and_flags_uncertain(tmp_path):
    c = Corpus([_rec(doi="10.1/a"), _rec(doi="10.1/b"),  # same title, different DOIs (e.g. erratum)
                _rec(title="Franchising in emerging markets: a review", authors=["Other, Person"], year=2021)])
    clean, _ = deduplicate(c, review_path=tmp_path / "review.csv")
    assert len(clean) == 3
    import pandas as pd
    assert len(pd.read_csv(tmp_path / "review.csv")) >= 1


def test_merge_policy_override():
    a, b = _rec(origin="scopus", abstract="S"), _rec(origin="wos", abstract="W")
    assert merge_records([a, b]).abstract == "S"
    assert merge_records([a, b], policy={"abstract": ["wos"]}).abstract == "W"


def test_local_citations():
    a = Record(title="a", doi="10.1/a", id="A")
    b = Record(title="b", doi="10.1/b", references=["10.1/a"], id="B")
    c = Corpus()
    c.records = [a, b]
    assert local_citations(c) == {"A": 1, "B": 0}


def test_copyright_no_false_positive():
    t = "We compare 2019 elsevier data with the rest. Firms use (c) clauses. Then we conclude."
    assert strip_copyright(t) == t


def test_gephi_export_with_missing_years(tmp_path):
    import networkx as nx

    from bibnim.networks import to_gephi
    G = nx.Graph()
    G.add_node("a", year=2020, title="x", cluster=1)
    G.add_node("b", year=None, title="", cluster=1)
    G.add_edge("a", "b", weight=1)
    to_gephi(G, tmp_path / "g.gexf")
    assert (tmp_path / "g.gexf").stat().st_size > 0


def test_wos_early_access_year(tmp_path):
    p = tmp_path / "ea.txt"
    p.write_text(WOS_TXT.replace("PY 2021\n", "EA DEC 2020\n"), encoding="utf-8")
    assert read_file(p)[0].year == 2020


def test_read_files_skips_unknown(tmp_path, capsys):
    from bibnim.io import read_files
    (tmp_path / "scopus.csv").write_text(SCOPUS_CSV, encoding="utf-8")
    (tmp_path / "results.xlsx").write_bytes(b"PK\x03\x04 not an export")
    c = read_files(sorted(tmp_path.iterdir()))
    assert len(c) == 1 and "Skipped results.xlsx" in capsys.readouterr().out
