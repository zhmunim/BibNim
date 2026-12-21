# bibnim

**Clean, merge and map bibliographic data from Scopus, Web of Science and OpenAlex, for bibliometric and systematic literature reviews.**

Developed by **Ziaul Haque Munim**.

Most bibliometric tools start with a single database export and finish with charts. bibnim
puts most of its effort into the part that decides whether those charts can be trusted, which is
**preparing and merging data from several databases**. It then turns the science maps into an
interactive **atlas** of the field, and into structured reading, coding and theory-building work.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/zhmunim/BibNim/blob/main/notebooks/bibnim_colab_quickstart.ipynb)

## Analyse your own data

Pick one of three ways. All of them produce the same results.

### A. Google Colab: no installation, no code

Click **Open in Colab** above and run the cells from top to bottom. In cell 2, choose
**upload my own files** and select your exports. A step-by-step guide for beginners comes with
the notebook.

### B. A project folder and two commands (recommended for a real review)

```bash
pip install git+https://github.com/zhmunim/BibNim.git
bibnim init my_review --title "Circular economy and AI"
#   copy your exports into my_review/data/
bibnim run my_review
#   open my_review/results/analysis/atlas.html
```

`bibnim.toml` in the folder holds every setting (thresholds, cluster resolution, thesaurus), so the
analysis can be repeated exactly. Your decisions are re-applied on every run: duplicate pairs you
marked in `results/prepared/review_pairs.csv`, and keyword merges you accepted in `thesaurus.csv`.
To add new exports later, drop them in `data/` and run again.

### C. Python

[`examples/run_my_analysis.py`](examples/run_my_analysis.py) is a complete, commented script to copy:

```python
from bibnim import prepare
from bibnim.analysis import analyze

corpus = prepare(["data/scopus.csv", "data/savedrecs.txt"], "results/prepared")
results = analyze(corpus, "results/analysis", title="My literature review")
results["bursts_keywords"]          # every result is also a table in results/analysis/tables/
```

### What to export

| Database | Export | File |
|---|---|---|
| Scopus | Export → CSV, with every information group ticked, **including References** | `scopus.csv` |
| Web of Science | Export → Plain text file → **Full Record and Cited References** | `savedrecs.txt` |
| OpenAlex | `bibnim search "your query" --from-year 2010` (free, no account) | `openalex.jsonl` |
| Zotero, Mendeley, EndNote, others | RIS or BibTeX | `.ris`, `.bib` |

Large searches can be exported in several files (for example by year). bibnim merges them and removes the overlap.

### What you get

| File | What it is |
|---|---|
| `prepared/quality_report.md` | Records per database, overlap, duplicates removed, field completeness: ready for your methods section |
| `prepared/corpus.csv` | The clean, merged dataset (opens in Excel) |
| `analysis/atlas.html` | **The atlas**: the whole analysis as one interactive report, with sentences written from your data |
| `analysis/interactive/*.html` | Interactive maps (coupling, co-citation, keywords) with threshold sliders |
| `analysis/figures/*.png, *.svg` | Publication-quality figures (300 dpi PNG and SVG) |
| `analysis/tables/*.csv` | Every number behind the figures |
| `analysis/coding_sheet.xlsx` | Coding sheet for content analysis, one tab per research front |
| `analysis/networks/` | Networks for VOSviewer and Gephi |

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

## 3. The atlas

`analysis/atlas.html` is a single file that works offline and can be sent to co-authors or reviewers.
It reads like a report and takes ideas from CiteSpace, VOSviewer and data journalism:

- **Research fronts**: a bibliographic coupling map, with clusters named the way a map names regions.
- **Where the field comes from**: a timeline of intellectual traditions, after CiteSpace's timeline
  view. Each co-citation cluster is a band; cited works sit at their publication year; arcs join works
  cited together. Bursting works are filled dark, and works with betweenness centrality of 0.1 or more,
  which link traditions, get a ring.
- **What surged when**: citation and keyword **bursts** (Kleinberg's algorithm), with the bursts
  still running in the last year highlighted. These are the field's current hot topics.
- **Which roots each front draws on**: a flow diagram from research fronts to intellectual traditions.
- **Themes and their maturity**: Callon's strategic diagram.
- **The fronts, one by one**: key papers, roots and new keywords of each front.
- **How this atlas was made**: modularity and silhouette of each clustering, with how to read them, and
  the method references.

Every section opens with sentences written from the data, for example: *"Still bursting in 2025:
digitalization and artificial intelligence."* Every figure has a **Download SVG** button.

Clusters are named by their most distinctive terms, using the **log-likelihood ratio** of terms in
titles and keywords. Intellectual traditions are named from the documents that cite them, as in
CiteSpace. The same analyses are available as tables (`bursts_*.csv`, `cluster_quality.csv`) and as
static figures (`knowledge_base_timeline`, `bursts_keywords`, `bursts_references`).

## 4. Interactive maps and publication-quality figures

`bibnim analyze` writes one **interactive map** per science map to `analysis/interactive/`:
`coupling.html` (research fronts), `cocitation.html` (knowledge base) and `keywords.html`
(conceptual structure). Each is a single file that works offline, in Colab (`colab.show_explorer(...)`),
Jupyter or any browser, and can be shared as is.

- **You choose the thresholds** with sliders (minimum occurrences or citations, minimum link
  strength, maximum nodes, cluster resolution). Clusters (Louvain) and the layout (ForceAtlas2) are
  recomputed live in the browser.
- **Colour** by cluster, by (mean) publication year (an overlay map of what is new), or by citation impact.
- **Link weights**: association strength or Salton's cosine, or raw counts.
- Clusters are **named automatically**. Coupling clusters get their most distinctive keywords
  (tf-idf); the other maps get their biggest nodes.
- Click a node for its details, strongest links and most cited documents. Search, hide clusters,
  download the map as PNG or the clusters as CSV.
- **Insights panel**: *bridges* (nodes whose links spread across clusters, by participation
  coefficient) and the most recent topics or works.

Static figures in `analysis/figures/` are ready for journals (PNG at 300 dpi and SVG). They use a
ForceAtlas2 layout, colourblind-checked cluster colours, collision-free labels and named clusters:

- `network_coupling`, `network_cocitation`, `network_keywords`, plus `network_keywords_by_year`
  (an overlay map coloured by mean publication year).
- `fronts_to_knowledge_bases`: an alluvial diagram showing which knowledge base (co-citation
  cluster) each research front (coupling cluster) draws on. It's also interactive in
  `interactive/fronts_to_knowledge_bases.html` when plotly is installed.
- `tables/bridges_*.csv`: bridge nodes with participation coefficient and betweenness.

### You decide what gets merged

In Colab or Jupyter, `colab.review_keywords()` shows every suggested keyword merge with
**Accept / Reject** buttons, an editable replacement and a box for your own merges.
`colab.review_duplicates()` shows uncertain duplicates side by side with **Same paper / Different**.
All decisions are saved (`keyword_decisions.csv`, `review_pairs.csv`) for your methods section.
In a terminal: `bibnim review-keywords prepared/corpus.jsonl prepared/synonym_suggestions.csv`.

## 5. Systematic review workflow with PRISMA 2020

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
- [ ] Thematic evolution across periods (Sankey)
- [ ] Historiograph (citation network over time)
- [ ] Screening prioritisation (active learning) and optional AI-assisted extraction of theories from abstracts, always confirmed by a human
- [ ] Interactive app (Streamlit) for people who don't code
- [ ] Documentation site and a JOSS / Scientometrics software paper

## Author

bibnim was founded and is developed by **Ziaul Haque Munim** ([github.com/zhmunim](https://github.com/zhmunim)).

If you use bibnim in a publication, please cite it:

> Munim, Z. H. (2026). *bibnim: cleaning, merging and mapping bibliographic data for bibliometric and systematic literature reviews* (Version 0.3.0) [Computer software]. https://github.com/zhmunim/BibNim

## Contributing and citation

Issues and pull requests are welcome at [github.com/zhmunim/BibNim](https://github.com/zhmunim/BibNim/issues). Please add a test for every importer quirk you fix:
real exports are where the bugs hide.

MIT licence.
