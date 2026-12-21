"""Generate a SYNTHETIC demo dataset: the same fictional literature exported from Scopus,
Web of Science and OpenAlex, with the inconsistencies real exports have (overlap between
databases, capitalised WoS titles, publisher boilerplate, keyword spelling variants,
different reference formats, missing DOIs...). All records are invented.

    from bibnim.datasets import make_demo_data
    folder = make_demo_data("bibnim_demo")   # -> scopus.csv, savedrecs.txt, openalex.jsonl
"""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

STREAMS = {
    0: {"topic": ["family firm", "internationalization", "socioemotional wealth", "export"],
        "kw": ["family firms", "internationalisation", "socioemotional wealth", "export performance", "SMEs"]},
    1: {"topic": ["absorptive capacity", "knowledge transfer", "innovation", "subsidiary"],
        "kw": ["absorptive capacity", "knowledge transfer", "innovation", "subsidiaries", "organizational learning"]},
    2: {"topic": ["institutional distance", "entry mode", "emerging market", "FDI"],
        "kw": ["institutional theory", "entry mode", "emerging markets", "foreign direct investment", "institutional distance"]},
}
VARIANTS = {"internationalisation": ["internationalization", "Internationalisation"], "family firms": ["family firm", "Family business"],
            "organizational learning": ["organisational learning"], "SMEs": ["SME", "small and medium enterprises"],
            "subsidiaries": ["subsidiary"], "emerging markets": ["emerging market", "Emerging-markets"]}
THEORIES = ["resource-based view", "institutional theory", "agency theory", "uppsala model", "knowledge-based view"]
SURNAMES = ["Alon", "Andersen", "Berg", "Chen", "Costa", "Dabic", "Eriksson", "Garcia", "Hansen", "Ito", "Johanson",
            "Kumar", "Larsen", "Li", "Martin", "Nilsen", "Olsen", "Pereira", "Rossi", "Singh", "Tanaka", "Wang", "Yang", "Zahra"]
GIVEN = ["Anna", "Bjorn", "Carlos", "Daniel", "Eva", "Fei", "Giulia", "Hiro", "Ingrid", "Jonas", "Kari", "Lena", "Marco", "Nina", "Ola", "Priya"]
JOURNALS = [("International Business Review", "0969-5931", "INT BUS REV"),
            ("Journal of World Business", "1090-9516", "J WORLD BUS"),
            ("Multinational Business Review", "1525-383X", "MULTINATL BUS REV"),
            ("Journal of International Business Studies", "0047-2506", "J INT BUS STUD"),
            ("Management International Review", "0938-8249", "MANAG INT REV"),
            ("Journal of Business Research", "0148-2963", "J BUS RES")]
COUNTRIES = ["Norway", "Sweden", "Italy", "China", "United States", "United Kingdom", "Spain", "India", "Japan", "Germany"]
UNIS = {"Norway": "University of Agder", "Sweden": "Uppsala University", "Italy": "University of Bologna",
        "China": "Fudan University", "United States": "Rutgers University", "United Kingdom": "University of Leeds",
        "Spain": "University of Valencia", "India": "IIM Bangalore", "Japan": "Keio University", "Germany": "University of Mannheim"}


def person(rng):
    return rng.choice(GIVEN), rng.choice(SURNAMES)


def build(n_works=150, seed=7):
    rng = random.Random(seed)
    classics = []
    for s in STREAMS:
        for j in range(14):
            g, sn = person(rng)
            jn = rng.choice(JOURNALS)
            classics.append({"stream": s, "given": g, "surname": sn, "year": rng.randint(1977, 2008),
                             "journal": jn, "volume": str(rng.randint(5, 40)), "page": str(rng.randint(1, 900)),
                             "title": f"{rng.choice(['On', 'Toward', 'Rethinking', 'The theory of'])} {rng.choice(STREAMS[s]['topic'])} {j}",
                             "doi": f"10.9999/classic.{s}.{j}" if rng.random() < 0.7 else ""})
    works = []
    for i in range(n_works):
        s = i % 3
        year = rng.randint(2008, 2025)
        authors = [person(rng) for _ in range(rng.randint(1, 4))]
        cs = rng.sample(COUNTRIES, k=rng.randint(1, 2))
        jn = rng.choice(JOURNALS)
        t = STREAMS[s]["topic"]
        title = f"{rng.choice(['How', 'When', 'Why'])} {rng.choice(t)} shapes {rng.choice(t)}: evidence from {rng.choice(cs)} ({i})"
        kws = rng.sample(STREAMS[s]["kw"], k=3)
        if rng.random() < 0.25:  # some papers bridge streams
            kws.append(rng.choice(STREAMS[(s + rng.randint(1, 2)) % 3]["kw"]))
        if year >= 2022 and s == 1:
            kws.append("artificial intelligence")
        if year >= 2022 and s == 0:
            kws.append("digitalization")
        own = [c for c in classics if c["stream"] == s]
        refs = rng.sample(own, k=8) + rng.sample([c for c in classics if c["stream"] != s], k=2)
        earlier = [w for w in works if w["year"] < year and w["stream"] == s]
        cites = rng.sample(earlier, k=min(3, len(earlier)))
        works.append({
            "i": i, "stream": s, "year": year, "authors": authors, "countries": cs, "journal": jn,
            "volume": str(year - 1990), "page": str(rng.randint(1, 600)), "title": title,
            "abstract": f"This study examines {t[0]} and {t[1]} using {rng.choice(['survey', 'panel', 'case study'])} data "
                        f"drawing on {rng.choice(THEORIES)}.",
            "keywords": kws, "doi": f"10.9999/demo.{i}", "refs": refs, "cites": cites,
            "citations": max(0, int(rng.gauss(60, 40) * (2026 - year) / 10)),
        })
    return works, rng


def _kw_variant(k, rng):
    return rng.choice(VARIANTS[k]) if k in VARIANTS and rng.random() < 0.5 else k


def scopus_ref(c):
    return (f"{c['surname']}, {c['given'][0]}., {c['title']}, ({c['year']}) {c['journal'][0]}, "
            f"{c['volume']} (2), pp. {c['page']}-{int(c['page']) + 20}")


def scopus_ref_work(w):
    g, sn = w["authors"][0]
    return f"{sn}, {g[0]}., {w['title']}, ({w['year']}) {w['journal'][0]}, {w['volume']}, pp. {w['page']}-{int(w['page']) + 15}"


def wos_ref(c):
    s = f"{c['surname']} {c['given'][0]}, {c['year']}, {c['journal'][2]}, V{c['volume']}, P{c['page']}"
    return s + (f", DOI {c['doi']}" if c["doi"] else "")


def wos_ref_work(w):
    g, sn = w["authors"][0]
    return f"{sn} {g[0]}, {w['year']}, {w['journal'][2]}, V{w['volume']}, P{w['page']}, DOI {w['doi']}"


def write_scopus(works, path, rng):
    cols = ["Authors", "Author full names", "Author(s) ID", "Title", "Year", "Source title", "Volume", "Issue",
            "Art. No.", "Page start", "Page end", "Cited by", "DOI", "Link", "Affiliations", "Abstract",
            "Author Keywords", "Index Keywords", "References", "Language of Original Document", "Document Type",
            "ISSN", "Source", "EID"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols)
        wr.writeheader()
        for w in works:
            affs = [f"Department of Management, {UNIS[c]}, City, {c}" for c in w["countries"]]
            wr.writerow({
                "Authors": "; ".join(f"{sn} {g[0]}." for g, sn in w["authors"]),
                "Author full names": "; ".join(f"{sn}, {g} ({50000000 + sum(map(ord, sn + g))})" for g, sn in w["authors"]),
                "Title": w["title"], "Year": w["year"], "Source title": w["journal"][0], "Volume": w["volume"],
                "Issue": "3", "Page start": w["page"], "Page end": str(int(w["page"]) + 15),
                "Cited by": w["citations"] + rng.randint(0, 8),
                "DOI": w["doi"] if rng.random() > 0.08 else "",  # some Scopus records lack the DOI
                "Affiliations": "; ".join(affs),
                "Abstract": w["abstract"] + f" © {w['year']} Elsevier Ltd. All rights reserved.",
                "Author Keywords": "; ".join(_kw_variant(k, rng) for k in w["keywords"]),
                "Index Keywords": "; ".join(w["keywords"][:2]),
                "References": "; ".join([scopus_ref(c) for c in w["refs"]] + [scopus_ref_work(x) for x in w["cites"]]),
                "Language of Original Document": "English", "Document Type": rng.choice(["Article"] * 9 + ["Review"]),
                "ISSN": w["journal"][1].replace("-", ""), "Source": "Scopus", "EID": f"2-s2.0-{85000000000 + w['i']}",
            })


def write_wos(works, path, rng):
    lines = ["FN Clarivate Analytics Web of Science", "VR 1.0"]
    for w in works:
        title = w["title"]
        if rng.random() < 0.15:  # small title differences between databases
            title = title.replace(":", " -")
        lines.append("PT J")
        lines += [("AU " if k == 0 else "   ") + f"{sn}, {g[0]}" for k, (g, sn) in enumerate(w["authors"])]
        lines += [("AF " if k == 0 else "   ") + f"{sn}, {g}" for k, (g, sn) in enumerate(w["authors"])]
        lines += [f"TI {title}", f"SO {w['journal'][0].upper()}", "LA English",
                  f"DT {rng.choice(['Article', 'Article', 'Article; Early Access', 'Review'])}",
                  "DE " + "; ".join(_kw_variant(k, rng) for k in w["keywords"]),
                  "ID " + "; ".join(k.upper() for k in w["keywords"][1:]),
                  f"AB {w['abstract']} (C) {w['year']} Elsevier Ltd. All rights reserved."]
        wos_country = {"United States": "USA", "United Kingdom": "England"}
        lines += [("C1 " if k == 0 else "   ") + f"[{sn}, {g[0]}] {UNIS[c]}, Dept Management, City, {wos_country.get(c, c)}."
                  for k, ((g, sn), c) in enumerate(zip(w["authors"], w["countries"] * 4))]
        refs = [wos_ref(c) for c in w["refs"]] + [wos_ref_work(x) for x in w["cites"]]
        lines += [("CR " if k == 0 else "   ") + r for k, r in enumerate(refs)]
        lines += [f"NR {len(refs)}", f"TC {w['citations']}", f"Z9 {w['citations'] + 2}", f"SN {w['journal'][1]}",
                  f"PY {w['year']}", f"VL {w['volume']}", f"BP {w['page']}", f"EP {int(w['page']) + 15}",
                  f"DI {w['doi'].upper()}", f"UT WOS:{1000000000 + w['i']:015d}", "ER", ""]
    lines.append("EF")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def write_openalex(works, path, rng):
    with open(path, "w", encoding="utf-8") as fh:
        for w in works:
            words = w["abstract"].split()
            inv: dict[str, list[int]] = {}
            for k, word in enumerate(words):
                inv.setdefault(word, []).append(k)
            fh.write(json.dumps({
                "id": f"https://openalex.org/W{4000000000 + w['i']}",
                "doi": f"https://doi.org/{w['doi']}", "display_name": w["title"], "title": w["title"],
                "publication_year": w["year"], "type": "article", "language": "en",
                "primary_location": {"source": {"display_name": w["journal"][0], "issn_l": w["journal"][1]}},
                "biblio": {"volume": w["volume"], "first_page": w["page"]},
                "authorships": [{"author": {"display_name": f"{g} {sn}"},
                                 "institutions": [{"display_name": UNIS[c]}], "countries": [_iso(c)]}
                                for (g, sn), c in zip(w["authors"], w["countries"] * 4)],
                "keywords": [{"display_name": k.lower()} for k in w["keywords"][:2]],
                "topics": [{"display_name": STREAMS[w["stream"]]["topic"][0].title()}],
                "abstract_inverted_index": inv,
                # OpenAlex references are work ids; references to corpus works can be matched
                "referenced_works": [f"https://openalex.org/W{4000000000 + x['i']}" for x in w["cites"]],
                "cited_by_count": w["citations"] + rng.randint(0, 15),
            }) + "\n")


def _iso(c):
    return {"Norway": "NO", "Sweden": "SE", "Italy": "IT", "China": "CN", "United States": "US", "United Kingdom": "GB",
            "Spain": "ES", "India": "IN", "Japan": "JP", "Germany": "DE"}[c]


def make_demo_data(out: str | Path = "bibnim_demo", n_works: int = 150, answer_key: bool = False) -> Path:
    """Write the synthetic Scopus, Web of Science and OpenAlex exports to `out` and return the folder.
    answer_key=True also writes TRUTH.json with the true number of unique works (used by the tests)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    works, rng = build(n_works)
    # Each database covers a different, overlapping part of the literature
    scopus = [w for w in works if w["i"] % 10 != 0]
    wos = [w for w in works if w["i"] % 4 != 1]
    oa = [w for w in works if w["i"] % 3 != 2]
    write_scopus(scopus, out / "scopus.csv", rng)
    write_wos(wos, out / "savedrecs.txt", rng)
    write_openalex(oa, out / "openalex.jsonl", rng)
    if answer_key:
        (out / "TRUTH.json").write_text(json.dumps({"unique_works": n_works, "scopus": len(scopus), "wos": len(wos),
                                                    "openalex": len(oa)}, indent=2))
    return out


main = make_demo_data  # backwards-compatible name


if __name__ == "__main__":
    make_demo_data(*(sys.argv[1:2] or ["bibnim_demo"]))
