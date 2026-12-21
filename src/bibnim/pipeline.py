"""One-call data preparation: import -> clean -> merge/deduplicate -> harmonize -> report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .clean import clean_corpus, load_thesaurus, suggest_synonyms
from .dedup import deduplicate
from .io import read_file, read_files
from .models import Corpus
from .quality import quality_report


def prepare(
    inputs: list[str | Path] | dict[str, str | Path],
    out_dir: str | Path = "prepared",
    thesaurus: str | Path | None = None,
    title_threshold: float = 95.0,
    review_threshold: float = 85.0,
    policy: dict | None = None,
) -> Corpus:
    """Prepare a merged, clean corpus from several database exports.

    inputs   list of export files (format auto-detected), or {path: format}.
    Writes to out_dir:
        corpus.jsonl / corpus.csv   the merged corpus (jsonl keeps every field losslessly)
        duplicates.csv              every merged record and why it matched
        review_pairs.csv            uncertain pairs: fill 'decision' (same/different), then
                                    run `bibnim apply-review`
        cleaning_audit.csv          every value that was changed during cleaning
        synonym_suggestions.csv     keyword pairs to approve for the thesaurus
        quality_report.md           summary for the methods section
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if isinstance(inputs, dict):
        raw = Corpus()
        for path, fmt in inputs.items():
            raw = raw + read_file(path, fmt)
    else:
        raw = read_files(inputs)  # skips files that are not exports, with a warning

    th = load_thesaurus(thesaurus) if thesaurus else None
    audit1 = clean_corpus(raw, thesaurus=th)

    merged, dup_log = deduplicate(raw, title_threshold=title_threshold, review_threshold=review_threshold,
                                  policy=policy, review_path=out / "review_pairs.csv")
    # second pass: harmonize journal names / keywords now that databases are combined
    audit2 = clean_corpus(merged, thesaurus=th)
    audit = pd.concat([audit1.assign(stage="before merge"), audit2.assign(stage="after merge")], ignore_index=True)
    audit = audit[audit["records"] > 0]

    merged.save(out / "corpus.jsonl")
    merged.save(out / "corpus.csv")
    dup_log.to_csv(out / "duplicates.csv", index=False)
    audit.to_csv(out / "cleaning_audit.csv", index=False)
    suggest_synonyms(merged, path=out / "synonym_suggestions.csv")
    review = pd.read_csv(out / "review_pairs.csv")
    (out / "quality_report.md").write_text(
        quality_report(merged, raw=raw, duplicate_log=dup_log, review=review, audit=audit), encoding="utf-8")
    return merged
