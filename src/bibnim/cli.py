"""Command-line interface: `bibnim --help`."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import typer

app = typer.Typer(add_completion=False, help="Bibliometric analysis and systematic literature reviews.")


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
):
    """Performance analysis, science mapping and coding sheets for content analysis."""
    from .analysis import analyze as run
    from .models import Corpus

    run(Corpus.load(corpus), out, min_keyword=min_keyword, min_cocitation=min_cocitation,
        min_coupling=min_coupling, resolution=resolution)
    typer.echo(f"Results in {out}/ — start with {out}/README.md")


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
