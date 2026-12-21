"""Reproducible projects: one folder, one config file, one command.

    bibnim init my_review          # creates my_review/ with bibnim.toml and a data/ folder
    (copy your Scopus / WoS / OpenAlex exports into my_review/data/)
    bibnim run my_review           # prepare -> your decisions -> analysis -> atlas

Your decisions are kept in the project and re-applied on every run, so the analysis can be
repeated exactly (and updated when you add new exports):
    results/prepared/review_pairs.csv     duplicates you marked 'same' / 'different'
    thesaurus.csv                         keyword merges you accepted (label, replace by)
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

TEMPLATE = '''# bibnim project settings. Edit, then run:  bibnim run {name}
[project]
title = "{title}"          # shown on the atlas report
output = "results"           # folder for everything bibnim writes

[data]
folder = "data"              # put your Scopus .csv, WoS .txt, OpenAlex .jsonl, .bib or .ris exports here
# files = ["data/scopus.csv", "data/savedrecs.txt"]   # or list the files explicitly

[cleaning]
thesaurus = "thesaurus.csv"  # keyword merges you approved (created by colab.review_keywords or bibnim review-keywords)
title_threshold = 95         # title similarity (0-100) for automatic duplicate merging
review_threshold = 85        # similarity above which uncertain pairs are sent to you

[analysis]
min_keyword = 3              # thresholds for the static figures and tables
min_cocitation = 3           # (in the interactive maps you set them with sliders)
min_coupling = 2
resolution = 1.0             # higher = more, smaller clusters
'''

STEPS = """# {title}

1. Copy your exports into `data/`: Scopus CSV (all fields, with references), Web of Science
   plain text (Full Record and Cited References), OpenAlex `.jsonl`, `.bib` or `.ris`.
2. Run `bibnim run .` in this folder (or `bibnim run {name}` from the folder above).
3. Check `results/prepared/quality_report.md`. Then decide on uncertain duplicates and keyword merges:
   - duplicates: fill the `decision` column (same / different) in `results/prepared/review_pairs.csv`;
   - keywords: `bibnim review-keywords results/prepared/corpus.jsonl results/prepared/synonym_suggestions.csv`,
     then copy the accepted merges into `thesaurus.csv` (columns: label, replace by).
4. Run `bibnim run .` again. Your decisions are applied and the analysis is rebuilt.
5. Open `results/analysis/atlas.html` in a browser.
"""


def init_project(folder: str | Path, title: str = "My literature review") -> Path:
    folder = Path(folder)
    (folder / "data").mkdir(parents=True, exist_ok=True)
    cfg = folder / "bibnim.toml"
    if not cfg.exists():
        cfg.write_text(TEMPLATE.format(name=folder.name, title=title), encoding="utf-8")
    steps = folder / "README.md"
    if not steps.exists():
        steps.write_text(STEPS.format(name=folder.name, title=title), encoding="utf-8")
    return folder


def load_config(folder: str | Path) -> dict:
    folder = Path(folder)
    path = folder / "bibnim.toml" if folder.is_dir() else folder
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def run_project(folder: str | Path) -> dict:
    """Run the whole pipeline for a project folder and return the analysis results."""
    from .analysis import analyze
    from .clean import harmonize_keywords, load_thesaurus
    from .dedup import apply_review_decisions
    from .io import detect_format
    from .models import Corpus
    from .pipeline import prepare

    folder = Path(folder)
    root = folder if folder.is_dir() else folder.parent
    cfg = load_config(folder)
    proj, data, cl, an = cfg.get("project", {}), cfg.get("data", {}), cfg.get("cleaning", {}), cfg.get("analysis", {})
    out = root / proj.get("output", "results")
    prep_dir = out / "prepared"

    if data.get("files"):
        files = [root / f for f in data["files"]]
    else:
        files = []
        for p in sorted((root / data.get("folder", "data")).iterdir()):
            try:
                if p.is_file():
                    detect_format(p)
                    files.append(p)
            except ValueError:
                print(f"Skipped {p.name}: not a supported export.")
    if not files:
        raise SystemExit(f"No exports found. Put your files in {root / data.get('folder', 'data')}.")

    # keep decisions made on a previous run (prepare overwrites review_pairs.csv)
    old_pairs = prep_dir / "review_pairs.csv"
    saved = None
    if old_pairs.exists():
        import pandas as pd
        saved = pd.read_csv(old_pairs, dtype=str, keep_default_na=False)
        saved = saved[saved["decision"].str.strip() != ""]

    th_path = root / cl["thesaurus"] if cl.get("thesaurus") else None
    corpus = prepare(files, prep_dir, thesaurus=th_path if th_path and th_path.exists() else None,
                     title_threshold=cl.get("title_threshold", 95), review_threshold=cl.get("review_threshold", 85))

    if saved is not None and len(saved):
        import pandas as pd
        pairs = pd.read_csv(old_pairs, dtype=str, keep_default_na=False)
        key = lambda df: df["title_a"].str.lower() + "||" + df["title_b"].str.lower()  # noqa: E731
        decided = dict(zip(key(saved), saved["decision"]))
        pairs["decision"] = [decided.get(k, "") for k in key(pairs)]
        pairs.to_csv(old_pairs, index=False)
        corpus, n = apply_review_decisions(corpus, old_pairs)
        print(f"Re-applied your duplicate decisions: {n} more records merged.")
    if th_path and th_path.exists():
        harmonize_keywords(corpus, load_thesaurus(th_path))
    corpus.save(prep_dir / "corpus.jsonl")
    corpus.save(prep_dir / "corpus.csv")

    res = analyze(Corpus.load(prep_dir / "corpus.jsonl"), out / "analysis", min_keyword=an.get("min_keyword", 3),
                  min_cocitation=an.get("min_cocitation", 3), min_coupling=an.get("min_coupling", 2),
                  resolution=an.get("resolution", 1.0), title=proj.get("title", "Research landscape"))
    print(f"Done: {len(corpus)} documents. Open {out / 'analysis' / 'atlas.html'}")
    return res
