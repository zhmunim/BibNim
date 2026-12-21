"""Command-line interface: `bibnim --help`."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import typer

app = typer.Typer(add_completion=False, help="Bibliometric analysis and systematic literature reviews.")


@app.command()
def init(folder: Path = typer.Argument(..., help="New project folder"),
         title: str = typer.Option("My literature review", help="Title shown on the atlas")):
    """Create a project folder with a settings file (bibnim.toml) and a data/ folder."""
    from .project import init_project

    p = init_project(folder, title)
    typer.echo(f"Created {p}/. Copy your exports into {p / 'data'}/ and run:  bibnim run {p}")


@app.command()
def run(folder: Path = typer.Argument(Path("."), help="Project folder containing bibnim.toml")):
    """Run the whole analysis for a project: prepare, apply your decisions, analyse, build the atlas."""
    from .project import run_project

    run_project(folder)


@app.command()
def demo(out: Path = typer.Argument(Path("bibnim_demo"), help="Folder for the demo exports")):
    """Create synthetic Scopus, WoS and OpenAlex exports to practise with."""
    from .datasets import make_demo_data

    folder = make_demo_data(out)
    typer.echo(f"Demo exports written to {folder}/: scopus.csv, savedrecs.txt, openalex.jsonl")


@app.command()
def search(
    query: str = typer.Argument(..., help='OpenAlex search, e.g. "family firm internationalization"'),
    out: Path = typer.Option("openalex.jsonl", help="Where to save raw OpenAlex works (.jsonl)"),
    from_year: Optional[int] = typer.Option(None), to_year: Optional[int] = typer.Option(None),
    doc_type: Optional[str] = typer.Option(None, help="e.g. article"),
    max_results: int = typer.Option(2000), mailto: Optional[str] = typer.Option(None, help="Your email (faster API pool)"),
):
    """Search OpenAlex (free, no key) and save the results."""
    from .io import search_openalex

    filters = {}
    if from_year:
        filters["from_publication_date"] = f"{from_year}-01-01"
    if to_year:
        filters["to_publication_date"] = f"{to_year}-12-31"
    if doc_type:
        filters["type"] = doc_type
    c = search_openalex(query, filters=filters, max_results=max_results, mailto=mailto, save_raw=out)
    typer.echo(f"Saved {len(c)} works to {out}")


@app.command()
def prepare(
    files: List[Path] = typer.Argument(..., help="Exports from Scopus (.csv), WoS (.txt), OpenAlex (.jsonl), .bib, .ris"),
    out: Path = typer.Option("prepared", help="Output folder"),
    thesaurus: Optional[Path] = typer.Option(None, help="CSV with label / replace by columns"),
    title_threshold: float = typer.Option(95.0, help="Title similarity (0-100) to merge automatically"),
    review_threshold: float = typer.Option(85.0, help="Title similarity above which pairs go to manual review"),
):
    """Import, clean, merge and deduplicate exports from several databases."""
    from .pipeline import prepare as run

    c = run(files, out, thesaurus=thesaurus, title_threshold=title_threshold, review_threshold=review_threshold)
    typer.echo(f"{len(c)} unique records written to {out}/ — see {out}/quality_report.md")


@app.command("apply-review")
def apply_review(
    corpus: Path = typer.Argument(..., help="corpus.jsonl from `prepare`"),
    review: Path = typer.Argument(..., help="review_pairs.csv with the decision column filled"),
    out: Optional[Path] = typer.Option(None, help="Output corpus (default: overwrite input)"),
):
    """Merge the uncertain duplicate pairs you marked as 'same'."""
    from .dedup import apply_review_decisions
    from .models import Corpus

    c, n = apply_review_decisions(Corpus.load(corpus), review)
    c.save(out or corpus)
    typer.echo(f"Merged {n} records; {len(c)} remain.")


@app.command()
def clean_keywords(
    corpus: Path = typer.Argument(...), thesaurus: Path = typer.Argument(..., help="Approved thesaurus CSV"),
    out: Optional[Path] = typer.Option(None),
):
    """Apply an (approved) keyword thesaurus to a prepared corpus."""
    from .clean import harmonize_keywords, load_thesaurus
    from .models import Corpus

    c = Corpus.load(corpus)
    changes = harmonize_keywords(c, load_thesaurus(thesaurus))
    c.save(out or corpus)
    typer.echo(f"{sum(x['records'] for x in changes)} keyword occurrences changed.")


@app.command()
def analyze(
    corpus: Path = typer.Argument(...), out: Path = typer.Option("analysis"),
    min_keyword: int = typer.Option(3), min_cocitation: int = typer.Option(3),
    min_coupling: int = typer.Option(2), resolution: float = typer.Option(1.0, help="Higher = more, smaller clusters"),
    title: str = typer.Option("Research landscape", help="Title of the atlas report"),
):
    """Performance analysis, science mapping and coding sheets for content analysis."""
    from .analysis import analyze as run
    from .models import Corpus

    run(Corpus.load(corpus), out, min_keyword=min_keyword, min_cocitation=min_cocitation,
        min_coupling=min_coupling, resolution=resolution, title=title)
    typer.echo(f"Results in {out}/. Open {out}/atlas.html in a browser.")


@app.command()
def integrate(
    corpus: Path = typer.Argument(...), coded: Path = typer.Argument(..., help="Your completed coding_sheet.xlsx/csv"),
    out: Path = typer.Option("integrative_workbook.md"),
):
    """Build the integrative-analysis workbook from your coded content analysis."""
    from .analysis import integrate as run
    from .models import Corpus

    run(Corpus.load(corpus), coded, out)
    typer.echo(f"Workbook written to {out}")


@app.command()
def explore(
    corpus: Path = typer.Argument(..., help="corpus.jsonl from `prepare`"),
    kind: str = typer.Option("keywords", help="keywords | coupling | cocitation"),
    out: Optional[Path] = typer.Option(None, help="Output .html (default: <kind>.html)"),
):
    """Build one interactive map (thresholds chosen with sliders, live clustering)."""
    from .explorer import build_explorer
    from .models import Corpus

    path = out or Path(f"{kind}.html")
    build_explorer(Corpus.load(corpus), kind, path)
    typer.echo(f"Interactive {kind} map written to {path}. Open it in a browser.")


@app.command("review-keywords")
def review_keywords_cli(
    corpus: Path = typer.Argument(..., help="corpus.jsonl from `prepare`"),
    suggestions: Path = typer.Argument(..., help="synonym_suggestions.csv from `prepare`"),
):
    """Accept or reject each suggested keyword merge in the terminal (y = accept, n = reject, e = edit, q = stop)."""
    import pandas as pd

    from .clean import harmonize_keywords
    from .models import Corpus

    df = pd.read_csv(suggestions, dtype=str, keep_default_na=False)
    rows, accepted = [], {}
    for _, r in df.iterrows():
        ans = typer.prompt(f"'{r['label']}' -> '{r['replace by']}'  [y/n/e/q]", default="n").strip().lower()
        if ans == "q":
            break
        target = r["replace by"]
        if ans == "e":
            target = typer.prompt("Replace by", default=target)
            ans = "y"
        rows.append({"label": r["label"], "replace by": target, "decision": "accept" if ans == "y" else "reject"})
        if ans == "y":
            accepted[r["label"]] = target
    pd.DataFrame(rows).to_csv(Path(corpus).parent / "keyword_decisions.csv", index=False)
    c = Corpus.load(corpus)
    changes = harmonize_keywords(c, accepted) if accepted else []
    c.save(corpus)
    c.save(Path(corpus).with_suffix(".csv"))
    typer.echo(f"{len(accepted)} merges accepted, {len(rows) - len(accepted)} rejected; "
               f"{sum(x['records'] for x in changes)} keyword occurrences changed.")


@app.command("export")
def export(corpus: Path = typer.Argument(...), out: Path = typer.Argument(..., help=".ris, .csv or .jsonl")):
    """Export a corpus (e.g. to RIS for Zotero, Rayyan or ASReview)."""
    from .io import write_ris
    from .models import Corpus

    c = Corpus.load(corpus)
    write_ris(c, out) if out.suffix == ".ris" else c.save(out)
    typer.echo(f"Wrote {len(c)} records to {out}")


if __name__ == "__main__":
    app()
