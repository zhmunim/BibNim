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
