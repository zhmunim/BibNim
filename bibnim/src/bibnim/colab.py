"""Helpers that make bibnim easy to use in Google Colab (they also work in Jupyter and plain Python).

    from bibnim import colab
    colab.upload("my_data")              # opens Colab's file picker, saves files into my_data/
    colab.show_markdown("prepared/quality_report.md")
    colab.show_figure("analysis/figures/thematic_map.png")
    colab.download("analysis")           # zips a folder and downloads it to your computer
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd


def in_colab() -> bool:
    try:
        import google.colab  # noqa: F401
        return True
    except ImportError:
        return False


def upload(folder: str | Path = "my_data") -> list[Path]:
    """Ask for files with the browser's file picker and save them into `folder`.
    Outside Colab, copy your files into `folder` yourself; the files already there are returned."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if not in_colab():
        print(f"Not running in Colab: put your files in '{folder.resolve()}' and run this cell again.")
        return sorted(p for p in folder.iterdir() if p.is_file())
    from google.colab import files

    uploaded = files.upload()
    saved = []
    for name, data in uploaded.items():
        target = folder / Path(name).name
        target.write_bytes(data)
        if Path(name).exists() and Path(name).resolve() != target.resolve():
            Path(name).unlink()
        saved.append(target)
        print(f"Saved {target} ({len(data) / 1024:.0f} KB)")
    return saved


def download(path: str | Path) -> None:
    """Download a file, or a whole folder as a .zip, to your computer."""
    path = Path(path)
    if path.is_dir():
        path = Path(shutil.make_archive(str(path), "zip", root_dir=path))
    if in_colab():
        from google.colab import files

        files.download(str(path))
    else:
        print(f"Saved at {path.resolve()}")


def mount_drive(subfolder: str = "bibnim") -> Path:
    """Connect your Google Drive so results survive after the Colab session ends."""
    if not in_colab():
        p = Path(subfolder)
        p.mkdir(exist_ok=True)
        print(f"Not running in Colab: using the local folder {p.resolve()}")
        return p
    from google.colab import drive

    drive.mount("/content/drive")
    p = Path("/content/drive/MyDrive") / subfolder
    p.mkdir(parents=True, exist_ok=True)
    print(f"Your Google Drive folder: {p}")
    return p


def _display(obj) -> None:
    try:
        from IPython.display import display

        display(obj)
    except ImportError:
        print(obj)


def show_markdown(path_or_text: str | Path, max_chars: int | None = None) -> None:
    """Show a Markdown report (e.g. quality_report.md) nicely formatted in the notebook."""
    p = Path(str(path_or_text))
    text = p.read_text(encoding="utf-8") if len(str(path_or_text)) < 260 and p.exists() else str(path_or_text)
    if max_chars and len(text) > max_chars:
        text = text[:max_chars] + "\n\n*… (shortened; open the file for the rest)*"
    try:
        from IPython.display import Markdown

        _display(Markdown(text))
    except ImportError:
        print(text)


def show_figure(path: str | Path, width: int = 750) -> None:
    try:
        from IPython.display import Image

        _display(Image(filename=str(path), width=width))
    except ImportError:
        print(f"Figure saved at {path}")


def show_table(table: pd.DataFrame | str | Path, rows: int = 15) -> None:
    """Show the first rows of a table (a DataFrame, or a .csv / .xlsx file)."""
    if not isinstance(table, pd.DataFrame):
        p = Path(table)
        table = pd.read_excel(p) if p.suffix == ".xlsx" else pd.read_csv(p)
    _display(table.head(rows))


# --- interactive decisions (Colab / Jupyter) ------------------------------------------
def _widgets():
    try:
        import ipywidgets as w
        return w
    except ImportError:  # pragma: no cover
        raise ImportError("Interactive review needs ipywidgets (pre-installed in Colab): pip install ipywidgets") from None


class KeywordReview:
    """Accept or reject each suggested keyword merge, edit its target, add your own merges, then Apply.

    The decisions are saved (prepared/keyword_decisions.csv) so they can be reported and reused.
    """

    def __init__(self, suggestions="prepared/synonym_suggestions.csv", corpus="prepared/corpus.jsonl",
                 thesaurus_out="prepared/thesaurus.csv", max_rows=300):
        w = _widgets()
        self.corpus_path, self.thesaurus_out = Path(corpus), Path(thesaurus_out)
        df = pd.read_csv(suggestions, dtype=str, keep_default_na=False) if Path(suggestions).exists() else pd.DataFrame()
        self.df = df.head(max_rows).reset_index(drop=True)
        self.rows = []
        items = []
        for i, r in self.df.iterrows():
            choice = w.ToggleButtons(options=["Accept", "Reject", "Later"], value="Later", style={"button_width": "64px"})
            target = w.Text(value=r["replace by"], layout=w.Layout(width="260px"))
            info = w.HTML(f"<b>{_e(r['label'])}</b> <span style='color:#666'>({r.get('label_n', '')}×)</span> &nbsp;→")
            hint = w.HTML(f"<span style='color:#666'>({r.get('replace_by_n', '')}×, {_e(r.get('score', ''))})</span>")
            self.rows.append((choice, target))
            items.append(w.HBox([choice, info, target, hint], layout=w.Layout(align_items="center")))
        self.extra = w.Textarea(placeholder="Your own merges, one per line:  old term => new term", layout=w.Layout(width="100%", height="70px"))
        self.out = w.Output()
        b_all = w.Button(description="Accept all", icon="check")
        b_none = w.Button(description="Reject all", icon="times")
        b_apply = w.Button(description="Apply decisions", button_style="primary", icon="play")
        b_all.on_click(lambda _: self.set_all("Accept"))
        b_none.on_click(lambda _: self.set_all("Reject"))
        b_apply.on_click(lambda _: self.apply())
        head = w.HTML(f"<h4 style='margin:4px 0'>Keyword merges to review: {len(self.df)}</h4>"
                      "<div style='color:#555'>Accept a merge, reject it, or edit the replacement before accepting. "
                      "Undecided rows are not applied.</div>")
        body = w.VBox(items, layout=w.Layout(max_height="520px", overflow="auto", border="1px solid #ddd", padding="6px"))
        self.widget = w.VBox([head, w.HBox([b_all, b_none]), body if items else w.HTML("<i>No suggestions.</i>"),
                              self.extra, b_apply, self.out])

    def set_all(self, value: str) -> None:
        for choice, _ in self.rows:
            choice.value = value

    def decisions(self) -> pd.DataFrame:
        rows = [{"label": r["label"], "replace by": t.value.strip().lower(), "decision": c.value.lower(),
                 "approve": "yes" if c.value == "Accept" else ""} for (_, r), (c, t) in zip(self.df.iterrows(), self.rows)]
        for line in self.extra.value.splitlines():
            if "=>" in line:
                a, b = (x.strip().lower() for x in line.split("=>", 1))
                if a:
                    rows.append({"label": a, "replace by": b, "decision": "own", "approve": "yes"})
        return pd.DataFrame(rows, columns=["label", "replace by", "decision", "approve"])

    def apply(self) -> int:
        from .clean import harmonize_keywords
        from .models import Corpus

        dec = self.decisions()
        dec.to_csv(self.corpus_path.parent / "keyword_decisions.csv", index=False)
        ok = dec[dec["approve"] == "yes"]
        ok[["label", "replace by", "approve"]].to_csv(self.thesaurus_out, index=False)
        corpus = Corpus.load(self.corpus_path)
        changes = harmonize_keywords(corpus, dict(zip(ok["label"], ok["replace by"]))) if len(ok) else []
        corpus.save(self.corpus_path)
        corpus.save(self.corpus_path.with_suffix(".csv"))
        n = sum(c["records"] for c in changes)
        msg = (f"Applied {len(ok)} merges ({(dec['decision'] == 'reject').sum()} rejected, "
               f"{(dec['decision'] == 'later').sum()} undecided): {n} keyword occurrences changed. Saved {self.corpus_path}.")
        with self.out:
            self.out.clear_output()
            print(msg)
        return n

    def _ipython_display_(self):
        if not getattr(self, "_shown", False):
            self._shown = True
            _display(self.widget)


class DuplicateReview:
    """Decide for each uncertain pair whether it is the same paper, then Apply."""

    def __init__(self, pairs="prepared/review_pairs.csv", corpus="prepared/corpus.jsonl", max_rows=300):
        w = _widgets()
        self.pairs_path, self.corpus_path = Path(pairs), Path(corpus)
        df = pd.read_csv(pairs, dtype=str, keep_default_na=False) if Path(pairs).exists() else pd.DataFrame()
        self.df = df.head(max_rows).reset_index(drop=True)
        self.choices, items = [], []
        for _, r in self.df.iterrows():
            choice = w.ToggleButtons(options=["Same paper", "Different", "Later"], value="Later", style={"button_width": "84px"})
            card = lambda s: (f"<div style='width:330px;padding:4px 8px;border-left:3px solid #ddd'><b>{_e(r['title_' + s])}</b><br>"  # noqa: E731
                              f"<span style='color:#555'>{_e(r['first_author_' + s])} · {_e(r['year_' + s])} · {_e(r['source_' + s])}"
                              f"<br>DOI: {_e(r['doi_' + s]) or '–'} · from {_e(r['origin_' + s])}</span></div>")
            items.append(w.VBox([w.HTML(f"<span style='color:#666'>Title similarity {r['title_score']}%"
                                        f"{'' if r['same_first_author'] == 'True' else ' · different first author'}</span>"),
                                 w.HBox([w.HTML(card("a")), w.HTML(card("b"))]), choice],
                                layout=w.Layout(border_bottom="1px solid #eee", padding="6px 0")))
            self.choices.append(choice)
        self.out = w.Output()
        b_diff = w.Button(description="All different")
        b_apply = w.Button(description="Apply decisions", button_style="primary", icon="play")
        b_diff.on_click(lambda _: [setattr(c, "value", "Different") for c in self.choices])
        b_apply.on_click(lambda _: self.apply())
        head = w.HTML(f"<h4 style='margin:4px 0'>Possible duplicates to review: {len(self.df)}</h4>")
        body = w.VBox(items, layout=w.Layout(max_height="560px", overflow="auto", border="1px solid #ddd", padding="6px"))
        self.widget = w.VBox([head, b_diff, body if items else w.HTML("<i>No uncertain pairs.</i>"), b_apply, self.out])

    def apply(self) -> int:
        from .dedup import apply_review_decisions
        from .models import Corpus

        df = self.df.copy()
        df["decision"] = [{"Same paper": "same", "Different": "different"}.get(c.value, "") for c in self.choices]
        df.to_csv(self.pairs_path, index=False)
        corpus, n = apply_review_decisions(Corpus.load(self.corpus_path), self.pairs_path)
        corpus.save(self.corpus_path)
        corpus.save(self.corpus_path.with_suffix(".csv"))
        with self.out:
            self.out.clear_output()
            print(f"Merged {n} records. The corpus now has {len(corpus)} documents. Decisions saved in {self.pairs_path}.")
        return n

    def _ipython_display_(self):
        if not getattr(self, "_shown", False):
            self._shown = True
            _display(self.widget)


def _e(s) -> str:
    import html as _html
    return _html.escape(str(s))


def review_keywords(suggestions="prepared/synonym_suggestions.csv", corpus="prepared/corpus.jsonl") -> KeywordReview:
    """Show the keyword-merge suggestions with Accept / Reject buttons (Colab or Jupyter)."""
    r = KeywordReview(suggestions, corpus)
    r._ipython_display_()
    return r


def review_duplicates(pairs="prepared/review_pairs.csv", corpus="prepared/corpus.jsonl") -> DuplicateReview:
    """Show the uncertain duplicate pairs side by side with Same / Different buttons."""
    r = DuplicateReview(pairs, corpus)
    r._ipython_display_()
    return r


def show_explorer(path: str | Path, height: int = 780) -> None:
    """Show an interactive map (from analysis/interactive/) inside the notebook."""
    import html as _html

    page = Path(path).read_text(encoding="utf-8")
    try:
        from IPython.display import HTML
        _display(HTML(f'<iframe srcdoc="{_html.escape(page, quote=True)}" style="width:100%;height:{height}px;'
                      f'border:1px solid #ddd;border-radius:8px" sandbox="allow-scripts allow-downloads allow-popups"></iframe>'))
    except ImportError:
        print(f"Open {Path(path).resolve()} in a browser.")
