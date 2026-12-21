# bibnim

**Clean, merge and analyse bibliographic data for bibliometric and systematic literature reviews.**

Most bibliometric tools start with a single database export and finish with charts. bibnim
puts most of its effort into the part that decides whether those charts can be trusted, which is
**preparing and merging data from several databases**. It then takes the review past the charts:
the science maps become structured reading, coding and theory-building work.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/zhmunim/BibNim/blob/main/notebooks/bibnim_colab_quickstart.ipynb)

**No coding needed:** open `notebooks/bibnim_colab_quickstart.ipynb` in Google Colab and run the cells from top to bottom.
The notebook installs bibnim, offers demo data, and walks through every step with drop-down settings.

```bash
pip install git+https://github.com/zhmunim/BibNim.git   # until bibnim is on PyPI
bibnim demo bibnim_demo       # synthetic exports to practise with
bibnim prepare scopus.csv savedrecs.txt openalex.jsonl --out prepared
bibnim analyze prepared/corpus.jsonl --out analysis
```

---

## 1. Data preparation: merging Scopus, Web of Science, OpenAlex and more

| Problem when combining databases | What bibnim does |
|---|---|
| Every database exports a different format | Reads Scopus CSV, WoS plain text, OpenAlex (API or JSON), BibTeX and RIS into one data model |
| The same paper appears 2–3 times | Matches on DOI, then on fuzzy title + first author + year; **borderline pairs go to a review file** instead of being merged silently |
| Records disagree (abstract, affiliations, citations…) | A **merge policy** sets which database wins for each field; every value records **where it came from** (`provenance`); each database's citation count is kept |
| Cited references are written differently (`Aria, M., … (2017) J. Informetrics, 11 (4), pp. 959-975` vs `Aria M, 2017, J INFORMETR, V11, P959, DOI …` vs `W2755…`) | Each reference is turned into one key (the DOI, or author-year-volume-page). Scopus references without a DOI are linked to the DOI that WoS gives, so **co-citation and coupling work on merged data** |
| `INTERNATIONAL BUSINESS REVIEW` vs `International Business Review` | Journal names are grouped by ISSN or normalized name and given one display form |
| `internationalisation` / `Internationalization` / `family firm` / `family firms` | Merges case, hyphen, plural and UK/US variants; suggests synonyms and acronyms (`smes` → `small and medium enterprises`) for **you to approve**; supports a VOSviewer-style thesaurus |
| `Smith J.` / `SMITH, J` / `John Smith` | Standardizes names; upgrades initials to full names only when that can't merge two different people |
| `© 2020 Elsevier Ltd. All rights reserved.` in abstracts, HTML tags, Unicode noise | Removed (it pollutes text mining and keyword analysis) |
| `Article; Early Access`, `Proceedings Paper`, `journal-article`, `en`/`eng` | Mapped to one vocabulary for document types and languages |

`prepare` writes:

```
prepared/
  corpus.jsonl            merged corpus (lossless); corpus.csv for Excel
  quality_report.md       records per database, overlap, field completeness before/after,
                          citation agreement between databases, reference matching, flagged records
  duplicates.csv          every merged record and how it was matched
  review_pairs.csv        uncertain duplicates: fill `decision` (same/different) and run apply-review
  cleaning_audit.csv      every value that cleaning changed
  synonym_suggestions.csv keyword merges to approve (approve = yes), then use as thesaurus
```

```bash
bibnim apply-review prepared/corpus.jsonl prepared/review_pairs.csv
bibnim clean-keywords prepared/corpus.jsonl prepared/synonym_suggestions.csv
```

The quality report is written to go straight into a methods section: it states how many records
came from each database, how much the databases overlapped, how duplicates were found and what
was cleaned.

## 2. A hybrid review method, not just charts

Bibliometric reviews are often criticised for describing a field without advancing theory: the
software makes counting and mapping easy, and reading gets squeezed out. bibnim follows a
four-stage hybrid method (performance analysis → science mapping → content analysis →
integrative analysis) and gives you the materials for every stage:

| Stage | Output |
|---|---|
| **Performance analysis** | Main indicators, annual production, top authors / sources / countries, Lotka and Bradford, local vs global citations, and a **"read these first" list** |
| **Science mapping** | **Both** bibliographic coupling (research fronts) and co-citation (knowledge bases), plus a **cross-tab of which knowledge base each research front draws on**; keyword co-occurrence; thematic map; collaboration networks; export to VOSviewer and Gephi |
| **Content analysis** | `coding_sheet.xlsx`: one tab per cluster, central papers first, metadata pre-filled, codebook columns (theories, constructs, method, context, variables, findings…) |
| **Integrative analysis** | `bibnim integrate` reads your coded sheet and produces theory prevalence per cluster, a **theory landscape** (theories that cross clusters, recent theories, minority theories), emerging keywords, and a workbook that puts the guiding questions next to this evidence |

The integrative analysis itself is the researcher's job; bibnim organizes the evidence for it.

The approach follows *Reconciling Qualitative and Quantitative Approaches within Bibliometrics*,
Multinational Business Review (forthcoming), and the guidelines it builds on (Zupic & Čater, 2015;
Donthu et al., 2021; Mukherjee et al., 2022; Lim & Kumar, 2024).

## 3. Systematic review workflow with PRISMA 2020

```python
from bibnim import Review, read_file

rv = Review("my-review")
rv.add_source("Scopus", read_file("scopus.csv"))
rv.add_source("Web of Science", read_file("savedrecs.txt"))
rv.deduplicate(review_path="review_pairs.csv")
rv.apply_criteria(years=(2010, 2025), languages=["English"], doc_types=["article", "review"])

rv.export_screening("title_abstract.xlsx")              # reviewers fill: include / exclude / maybe
rv.import_screening("title_abstract.xlsx")
rv.export_screening("full_text.xlsx", stage="full_text") # include / exclude (+ reason) / not_retrieved
rv.import_screening("full_text.xlsx", stage="full_text")

rv.plot_prisma("prisma.png")
rv.save("review_project")                                 # resume later with Review.load(...)
included = rv.included()
```

`cohen_kappa(sheet_a, sheet_b)` measures agreement between two screeners and lists the conflicts.
`write_ris()` / `bibnim export corpus.jsonl out.ris` sends records to Zotero, Rayyan or ASReview.

## Python API

```python
from bibnim import prepare, Corpus
from bibnim import metrics, networks, hybrid

c = prepare(["scopus.csv", "savedrecs.txt"], out_dir="prepared")
metrics.reading_list(c)                       # what to read first
bc = networks.coupling(c); networks.cluster(bc)
cc = networks.cocitation(c, min_citations=3); networks.cluster(cc)
networks.cluster_crosstab(bc, cc, c)          # fronts x knowledge bases
themes, _ = networks.thematic_map(c)
```

## Try it

`bibnim demo` (or `bibnim.datasets.make_demo_data()`) generates a **synthetic** literature (150 fictional papers in three
research streams) exported in Scopus, WoS and OpenAlex formats, with the problems real exports have.
The test suite checks that bibnim recovers exactly the 150 unique works and the three streams.

```bash
bibnim demo demo
bibnim prepare demo/scopus.csv demo/savedrecs.txt demo/openalex.jsonl --out demo/prepared
bibnim analyze demo/prepared/corpus.jsonl --out demo/analysis
pytest
```

## Roadmap

- [ ] Dimensions, Lens.org, PubMed MEDLINE and Google Scholar (Publish or Perish) importers
- [ ] Resolve OpenAlex reference ids to DOIs in bulk (`refs.resolve_openalex_references`, needs internet) and fill missing DOIs/abstracts from OpenAlex/Crossref
- [ ] ORCID-based author disambiguation; institution name harmonization (ROR)
- [ ] Retraction checks (Retraction Watch / OpenAlex `is_retracted`)
- [ ] Faster fuzzy matching for very large corpora (blocking + vectorized similarity)
- [ ] Historiograph and thematic evolution across periods
- [ ] Screening prioritisation (active learning) and optional AI-assisted extraction of theories from abstracts, always confirmed by a human
- [ ] Interactive app (Streamlit) for people who don't code
- [ ] Documentation site and a JOSS / Scientometrics software paper

## Author

bibnim is developed by Professor Munim ([github.com/zhmunim](https://github.com/zhmunim)).

## Contributing and citation

Issues and pull requests are welcome at [github.com/zhmunim/BibNim](https://github.com/zhmunim/BibNim/issues). Please add a test for every importer quirk you fix:
real exports are where the bugs hide.

MIT licence.
