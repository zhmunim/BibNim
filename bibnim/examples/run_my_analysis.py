"""Analyse your own data with bibnim: a complete script to copy and adapt.

1. pip install git+https://github.com/zhmunim/BibNim.git
2. Put your exports in a folder (default: my_data/) and edit the settings below.
3. python run_my_analysis.py
4. Open results/analysis/atlas.html in a browser.

Each step writes its files, so you can stop after any step, look at the output, and run again.
"""

from pathlib import Path

from bibnim import Corpus, apply_review_decisions, prepare
from bibnim.analysis import analyze, integrate
from bibnim.clean import harmonize_keywords, load_thesaurus

# ---------------- settings: edit these ----------------
TITLE = "My literature review"           # shown on the atlas report
DATA = Path("my_data")                   # Scopus .csv, WoS .txt, OpenAlex .jsonl, .bib or .ris exports
OUT = Path("results")
THESAURUS = Path("thesaurus.csv")        # optional: keyword merges you approved (columns: label, replace by)
CODED_SHEET = Path("coding_sheet_coded.xlsx")  # optional: your completed coding sheet (step 5)

# ---------------- 1. clean and merge ----------------
files = sorted(p for p in DATA.iterdir() if p.suffix.lower() in {".csv", ".txt", ".jsonl", ".json", ".bib", ".ris"})
corpus = prepare(files, OUT / "prepared", thesaurus=THESAURUS if THESAURUS.exists() else None)
print(f"{len(corpus)} unique documents. Read {OUT / 'prepared' / 'quality_report.md'}")

# ---------------- 2. your decisions ----------------
# Duplicates: open results/prepared/review_pairs.csv, write same / different in the 'decision' column, save.
pairs = OUT / "prepared" / "review_pairs.csv"
corpus, merged = apply_review_decisions(corpus, pairs)
print(f"{merged} more records merged from your duplicate decisions.")

# Keywords: review results/prepared/synonym_suggestions.csv. Put the merges you accept in thesaurus.csv
# (or run:  bibnim review-keywords results/prepared/corpus.jsonl results/prepared/synonym_suggestions.csv).
if THESAURUS.exists():
    harmonize_keywords(corpus, load_thesaurus(THESAURUS))
corpus.save(OUT / "prepared" / "corpus.jsonl")

# ---------------- 3. analyse ----------------
results = analyze(corpus, OUT / "analysis", title=TITLE,
                  min_keyword=3, min_cocitation=3, min_coupling=2, resolution=1.0)

# ---------------- 4. look at the results ----------------
print(results["summary"].to_string(index=False))
print("Research fronts:", results["cluster_names"]["coupling"])
print("Keyword bursts:\n", results["bursts_keywords"].head(10).to_string(index=False))
print(f"Open {OUT / 'analysis' / 'atlas.html'} for the full interactive report.")

# ---------------- 5. after coding the papers (optional) ----------------
# Fill in results/analysis/coding_sheet.xlsx (theories, methods, findings...), save it as CODED_SHEET, run again.
if CODED_SHEET.exists():
    integrate(Corpus.load(OUT / "prepared" / "corpus.jsonl"), CODED_SHEET, OUT / "analysis" / "integrative_workbook.md")
    print("Integrative-analysis workbook written.")
