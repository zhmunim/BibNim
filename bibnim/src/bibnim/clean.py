"""Cleaning and harmonization of bibliographic fields across databases.

Each function changes the corpus in place and returns audit rows
(step, field, before, after, records) so every change can be reported in the methods section.
`clean_corpus()` runs the full pipeline.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

from .models import Corpus, author_key

# --- text ------------------------------------------------------------------------
_COPYRIGHT = re.compile(r"\s*(?:©|\(c\)\s*\d{4}|copyright\s*(?:©|\(c\))?\s*\d{4}|"
                        r"published by (?:elsevier|emerald|springer|wiley|taylor)).*$", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")


def clean_text(s: str) -> str:
    """Unescape HTML entities, drop tags (e.g. <i>, <sub>), normalize Unicode and whitespace."""
    if not s:
        return ""
    s = html.unescape(_TAG.sub("", s))
    s = unicodedata.normalize("NFC", s).replace(" ", " ").replace("‐", "-").replace("‑", "-")
    return re.sub(r"\s+", " ", s).strip()


def strip_copyright(abstract: str) -> str:
    """Remove publisher boilerplate that Scopus/WoS append to abstracts (pollutes text mining)."""
    if not abstract:
        return ""
    m = _COPYRIGHT.search(abstract)
    # only cut boilerplate at the end of the abstract, never real text in the middle
    s = abstract[: m.start()].strip() if m and len(abstract) - m.start() < 400 and m.start() > 0 else abstract.strip()
    s = re.sub(r"\s*\[No abstract available\]\s*$", "", s, flags=re.I)
    return s


# --- controlled vocabularies ----------------------------------------------------
DOC_TYPES = {
    "article": "article", "journal article": "article", "journal-article": "article", "jour": "article",
    "article; early access": "article", "early access": "article", "article in press": "article",
    "review": "review", "review article": "review", "article; review": "review", "review; early access": "review",
    "conference paper": "conference paper", "proceedings paper": "conference paper",
    "article; proceedings paper": "conference paper", "proceedings-article": "conference paper",
    "conf": "conference paper", "inproceedings": "conference paper", "conference review": "conference paper",
    "book chapter": "book chapter", "book-chapter": "book chapter", "chap": "book chapter",
    "incollection": "book chapter", "article; book chapter": "book chapter",
    "book": "book", "monograph": "book",
    "editorial": "editorial", "editorial material": "editorial",
    "letter": "letter", "note": "note", "erratum": "erratum", "correction": "erratum",
    "retracted": "retraction", "retraction": "retraction", "book review": "book review",
    "data paper": "data paper", "dataset": "data paper", "preprint": "preprint", "posted-content": "preprint",
    "short survey": "review", "survey": "review", "paratext": "other", "meeting abstract": "other",
}

LANGUAGES = {
    "en": "English", "eng": "English", "english": "English", "es": "Spanish", "spa": "Spanish",
    "spanish": "Spanish", "pt": "Portuguese", "por": "Portuguese", "portuguese": "Portuguese",
    "de": "German", "ger": "German", "deu": "German", "german": "German", "fr": "French", "fre": "French",
    "fra": "French", "french": "French", "it": "Italian", "ita": "Italian", "italian": "Italian",
    "zh": "Chinese", "chi": "Chinese", "zho": "Chinese", "chinese": "Chinese", "ru": "Russian",
    "rus": "Russian", "russian": "Russian", "ja": "Japanese", "jpn": "Japanese", "japanese": "Japanese",
    "ko": "Korean", "kor": "Korean", "korean": "Korean", "tr": "Turkish", "tur": "Turkish",
    "turkish": "Turkish", "no": "Norwegian", "nb": "Norwegian", "nor": "Norwegian", "norwegian": "Norwegian",
    "sv": "Swedish", "swe": "Swedish", "swedish": "Swedish", "pl": "Polish", "pol": "Polish", "polish": "Polish",
    "nl": "Dutch", "dut": "Dutch", "nld": "Dutch", "dutch": "Dutch", "ar": "Arabic", "ara": "Arabic",
    "arabic": "Arabic", "fa": "Persian", "per": "Persian", "persian": "Persian",
}


def harmonize_doc_types(corpus: Corpus) -> list[dict]:
    changes: Counter = Counter()
    for r in corpus:
        new = DOC_TYPES.get(r.doc_type.strip().lower(), r.doc_type.strip().lower() or "unknown")
        if new != r.doc_type:
            changes[(r.doc_type, new)] += 1
            r.doc_type = new
    return [{"step": "document types", "field": "doc_type", "before": b, "after": a, "records": n}
            for (b, a), n in changes.items()]


def harmonize_languages(corpus: Corpus) -> list[dict]:
    changes: Counter = Counter()
    for r in corpus:
        first = re.split(r"[;,]", r.language)[0].strip() if r.language else ""
        new = LANGUAGES.get(first.lower(), first.title() if first else "")
        if new != r.language:
            changes[(r.language, new)] += 1
            r.language = new
    return [{"step": "languages", "field": "language", "before": b, "after": a, "records": n}
            for (b, a), n in changes.items()]


# --- sources (journals) ----------------------------------------------------------
def source_key(name: str) -> str:
    s = clean_text(name).lower().replace("&", " and ")
    s = re.sub(r"^the\s+", "", s)
    s = re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode())
    return re.sub(r"\s+", " ", s).strip()


def _display_case(variants: Counter) -> str:
    """Pick the best display form: prefer mixed case (WoS writes titles in CAPITALS)."""
    mixed = [(n, -len(v), v) for v, n in variants.items() if not v.isupper()]
    if mixed:
        return max(mixed)[2]
    v = variants.most_common(1)[0][0]
    small = {"and", "of", "the", "in", "for", "on", "&", "to", "a"}
    return " ".join(w.lower() if i and w.lower() in small else w.capitalize() for i, w in enumerate(v.split()))


def harmonize_sources(corpus: Corpus) -> list[dict]:
    """Group journal-name variants by ISSN (when known) or normalized name, then give each
    group one display name."""
    issn_of_key: dict[str, str] = {}
    for r in corpus:
        if r.source and r.issn:
            issn_of_key.setdefault(source_key(r.source), re.sub(r"[^0-9X]", "", r.issn.upper())[:8])
    groups: dict[str, Counter] = defaultdict(Counter)
    gkey = {}
    for r in corpus:
        if not r.source:
            continue
        k = source_key(r.source)
        g = issn_of_key.get(k) or k
        gkey[r.id] = g
        groups[g][clean_text(r.source)] += 1
    names = {g: _display_case(v) for g, v in groups.items()}
    changes: Counter = Counter()
    for r in corpus:
        if r.id in gkey:
            new = names[gkey[r.id]]
            if new != r.source:
                changes[(r.source, new)] += 1
                r.source = new
    return [{"step": "sources", "field": "source", "before": b, "after": a, "records": n}
            for (b, a), n in changes.items()]


# --- authors -------------------------------------------------------------------
def standardize_author(name: str) -> str:
    """Write every author as 'Surname, Given' (e.g. 'John Smith' -> 'Smith, John', 'SMITH J' -> 'Smith, J.')."""
    name = clean_text(re.sub(r"\s*\(\d+\)$", "", name))
    if not name:
        return ""
    if "," in name:
        surname, given = [p.strip() for p in name.split(",", 1)]
    else:
        parts = name.split()
        if len(parts) == 2 and re.fullmatch(r"[A-Z]{1,3}\.?", parts[1].replace(".", "")):
            surname, given = parts
        elif len(parts) == 1:
            return parts[0]
        else:
            surname, given = parts[-1], " ".join(parts[:-1])
    if surname.isupper() or surname.islower():
        surname = " ".join(w.capitalize() for w in surname.split())
    if re.fullmatch(r"[A-Z]{1,3}", given):  # WoS 'JA' -> 'J.A.'
        given = ".".join(given) + "."
    elif given.isupper() and len(given) > 3:
        given = given.title()
    return f"{surname}, {given}".strip(", ")


def harmonize_authors(corpus: Corpus) -> list[dict]:
    """Standardize author names; where one key (e.g. 'Smith J') has exactly one full-name
    variant ('Smith, John'), upgrade initials-only forms to it. Ambiguous keys are left alone
    (two different people can share surname and initial)."""
    for r in corpus:
        r.authors = [a for a in (standardize_author(x) for x in r.authors) if a]
    full: dict[str, set] = defaultdict(set)
    for r in corpus:
        for a in r.authors:
            given = a.split(",", 1)[1].strip() if "," in a else ""
            if len(re.sub(r"[^A-Za-zÀ-ÿ]", "", given)) > 2 and "." not in given.split()[0]:
                full[author_key(a)].add(a)
    changes: Counter = Counter()
    for r in corpus:
        new = []
        for a in r.authors:
            k = author_key(a)
            if len(full.get(k, ())) == 1 and a not in full[k]:
                target = next(iter(full[k]))
                changes[(a, target)] += 1
                a = target
            new.append(a)
        r.authors = new
    return [{"step": "authors", "field": "authors", "before": b, "after": a, "records": n}
            for (b, a), n in changes.items()]


# --- keywords ------------------------------------------------------------------
_UK_US = [(r"isation", "ization"), (r"ise\b", "ize"), (r"ising\b", "izing"), (r"ised\b", "ized"),
          (r"yse\b", "yze"), (r"our\b", "or"), (r"elling\b", "eling"),
          (r"elled\b", "eled"), (r"tre\b", "ter"), (r"ogue\b", "og")]
_KEEP_OUR = {"tourism", "four", "your", "hour", "pour", "flour", "tour", "detour", "contour", "labour market"}


def keyword_key(k: str) -> str:
    """Matching key that ignores case, punctuation, hyphens, UK/US spelling and simple plurals."""
    s = clean_text(k).lower().strip(" .;")
    s = re.sub(r"[-_/]", " ", s)
    s = re.sub(r"[^\w\s]", "", s)
    words = []
    for w in s.split():
        if w not in _KEEP_OUR and len(w) > 4:
            for a, b in _UK_US:
                w = re.sub(a, b, w)
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "sis")):
            w = w[:-1]
        words.append(w)
    return " ".join(words)


def load_thesaurus(path: str | Path) -> dict[str, str]:
    """CSV with columns 'label' and 'replace by' (VOSviewer style) or 'from' and 'to'.
    Rows with an 'approve' column that is not yes/y/1/true are skipped."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    cols = {c.lower().strip(): c for c in df.columns}
    src = cols.get("label") or cols.get("from") or cols.get("term")
    dst = cols.get("replace by") or cols.get("to") or cols.get("suggested")
    if not src or not dst:
        raise ValueError("Thesaurus needs 'label'/'replace by' or 'from'/'to' columns")
    if "approve" in cols:
        df = df[df[cols["approve"]].str.lower().isin(["yes", "y", "1", "true", "x"])]
    return {a.strip().lower(): b.strip().lower() for a, b in zip(df[src], df[dst]) if a.strip()}


def harmonize_keywords(corpus: Corpus, thesaurus: dict[str, str] | None = None,
                       fields: tuple[str, ...] = ("keywords", "index_keywords")) -> list[dict]:
    """Lower-case keywords, apply a thesaurus, then merge spelling variants that share a
    keyword_key() into their most frequent form. Empty thesaurus targets delete a term."""
    th = {keyword_key(k): v for k, v in (thesaurus or {}).items()}
    variants: dict[str, Counter] = defaultdict(Counter)
    for r in corpus:
        for f in fields:
            for k in getattr(r, f):
                base = clean_text(k).lower()
                k2 = th.get(keyword_key(base), base)
                if k2:
                    variants[keyword_key(k2)][k2] += 1
    canon = {key: c.most_common(1)[0][0] for key, c in variants.items()}
    changes: Counter = Counter()
    for r in corpus:
        for f in fields:
            new = []
            for k in getattr(r, f):
                base = clean_text(k).lower()
                k2 = th.get(keyword_key(base), base)
                if not k2:
                    changes[(k, "(removed)")] += 1
                    continue
                target = canon[keyword_key(k2)]
                if target != k:
                    changes[(k, target)] += 1
                if target not in new:
                    new.append(target)
            setattr(r, f, new)
    return [{"step": "keywords", "field": "keywords", "before": b, "after": a, "records": n}
            for (b, a), n in changes.items() if b.lower() != a]


def suggest_synonyms(corpus: Corpus, threshold: float = 88, min_occurrences: int = 2,
                     field: str = "keywords", path: str | Path | None = None) -> pd.DataFrame:
    """Suggest keyword pairs that may mean the same thing (e.g. 'smes' / 'small and medium enterprises'
    is beyond string matching, but 'firm performance' / 'firms performance' is not).
    Review the CSV, mark 'approve' = yes, then pass it to load_thesaurus()."""
    c = Counter(k for r in corpus for k in getattr(r, field))
    terms = [t for t, n in c.items() if n >= min_occurrences]
    rows = []
    for i, a in enumerate(terms):
        for b in terms[i + 1 :]:
            if keyword_key(a) == keyword_key(b):
                continue
            score = fuzz.token_sort_ratio(a, b)
            if score >= threshold:
                keep, drop = (a, b) if c[a] >= c[b] else (b, a)
                rows.append({"label": drop, "replace by": keep, "score": round(score, 1),
                             "label_n": c[drop], "replace_by_n": c[keep], "approve": ""})
    # acronyms: 'sme' vs 'small and medium enterprise'
    initials = {"".join(w[0] for w in keyword_key(t).split() if w not in ("and", "of", "the", "for", "in")): t
                for t in terms if len(t.split()) >= 2}
    for t in terms:
        k = keyword_key(t)
        if len(t.split()) == 1 and k in initials and t != initials[k]:
            rows.append({"label": t, "replace by": initials[k], "score": "acronym",
                         "label_n": c[t], "replace_by_n": c[initials[k]], "approve": ""})
    df = pd.DataFrame(rows, columns=["label", "replace by", "score", "label_n", "replace_by_n", "approve"])
    if path:
        df.to_csv(path, index=False)
    return df


# --- pipeline -----------------------------------------------------------------
def clean_corpus(corpus: Corpus, thesaurus: dict[str, str] | str | Path | None = None,
                 authors: bool = True, keywords: bool = True) -> pd.DataFrame:
    """Run every cleaning step. Returns an audit table of all changes."""
    if isinstance(thesaurus, (str, Path)):
        thesaurus = load_thesaurus(thesaurus)
    audit: list[dict] = []
    n_text = Counter()
    for r in corpus:
        for f in ("title", "abstract", "source"):
            v = getattr(r, f)
            new = clean_text(v)
            if f == "abstract":
                new = strip_copyright(new)
            if new != v:
                n_text[f] += 1
                setattr(r, f, new)
        r.title = r.title.rstrip(".")
    audit += [{"step": "text", "field": f, "before": "(markup, boilerplate, whitespace)", "after": "(cleaned)",
               "records": n} for f, n in n_text.items()]
    audit += harmonize_doc_types(corpus)
    audit += harmonize_languages(corpus)
    audit += harmonize_sources(corpus)
    if authors:
        audit += harmonize_authors(corpus)
    if keywords:
        audit += harmonize_keywords(corpus, thesaurus)
    return pd.DataFrame(audit, columns=["step", "field", "before", "after", "records"])
