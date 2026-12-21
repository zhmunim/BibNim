# Analysis results

150 documents. Tables are in `tables/`, figures in `figures/`, networks for Gephi/VOSviewer in `networks/`.

## 1. Performance analysis

| Indicator                       | Value     |
|:--------------------------------|:----------|
| Documents                       | 150       |
| Timespan                        | 2008–2025 |
| Sources (journals, books, etc.) | 6         |
| Annual growth rate (%)          | 3.22      |
| Average document age (years)    | 9.41      |
| Average citations per document  | 62.57     |
| References (unique)             | 129       |
| Author keywords (unique)        | 18        |
| Authors                         | 244       |
| Single-authored documents       | 37        |
| Co-authors per document         | 2.62      |
| International co-authorship (%) | 54.67     |

### Read these first
Ranked by local and global citations together. Read them before interpreting the maps.

| first_author   |   year | title                                                                                   |   global_citations |   local_citations |
|:---------------|-------:|:----------------------------------------------------------------------------------------|-------------------:|------------------:|
| Larsen K       |   2008 | When FDI shapes institutional distance: evidence from United Kingdom (8)                |                213 |                19 |
| Tanaka L       |   2010 | Why FDI shapes FDI: evidence from United Kingdom (41)                                   |                231 |                 8 |
| Olsen K        |   2008 | How internationalization shapes socioemotional wealth: evidence from United States (0)  |                133 |                24 |
| Chen B         |   2009 | When institutional distance shapes institutional distance: evidence from Italy (44)     |                159 |                 8 |
| Kumar F        |   2008 | How entry mode shapes entry mode: evidence from Germany (53)                            |                149 |                10 |
| Chen P         |   2010 | How innovation shapes innovation: evidence from Spain (31)                              |                125 |                12 |
| Rossi M        |   2011 | How family firm shapes internationalization: evidence from Italy (21)                   |                115 |                11 |
| Larsen P       |   2015 | Why socioemotional wealth shapes internationalization: evidence from United Kingdom (6) |                123 |                 8 |
| Kumar M        |   2009 | When emerging market shapes FDI - evidence from Spain (95)                              |                258 |                 3 |
| Eriksson A     |   2008 | How FDI shapes institutional distance: evidence from Spain (86)                         |                158 |                 4 |
| Hansen B       |   2008 | Why FDI shapes FDI: evidence from Japan (62)                                            |                145 |                 5 |
| Yang D         |   2011 | How institutional distance shapes institutional distance - evidence from Japan (56)     |                133 |                 5 |
| Johanson A     |   2011 | How knowledge transfer shapes innovation: evidence from United States (1)               |                 80 |                17 |
| Dabic K        |   2012 | How innovation shapes innovation: evidence from India (34)                              |                116 |                 5 |
| Andersen E     |   2010 | When internationalization shapes family firm: evidence from Germany (30)                |                107 |                 5 |
| Rossi B        |   2013 | When entry mode shapes emerging market: evidence from United States (113)               |                153 |                 3 |
| Yang P         |   2011 | How knowledge transfer shapes innovation: evidence from China (106)                     |                117 |                 3 |
| Rossi J        |   2017 | Why FDI shapes FDI: evidence from Italy (23)                                            |                 81 |                 7 |
| Martin H       |   2017 | How entry mode shapes FDI: evidence from India (14)                                     |                 94 |                 4 |
| Alon D         |   2013 | How subsidiary shapes knowledge transfer: evidence from Italy (28)                      |                 79 |                 7 |

## 2. Science mapping

| Network | Nodes | Edges | Clusters |
|---|---|---|---|
| coupling | 150 | 6300 | 3 |
| cocitation | 86 | 2062 | 3 |
| keywords | 18 | 119 | 3 |
| countries | 10 | 37 | 2 |

**Start with `atlas.html`**: the whole analysis as one interactive report, with sentences written from your data.


**Interactive maps** (open in a browser, or `colab.show_explorer(...)`): `interactive/coupling.html`, `interactive/cocitation.html`, `interactive/keywords.html`, `interactive/fronts_to_knowledge_bases.html`. Move the sliders to choose thresholds; clusters and layout update live.

**Coupling clusters:** 1. organizational learning, innovation, subsidiaries; 2. institutional theory, foreign direct investment, entry mode; 3. socioemotional wealth, export performance, internationalisation

**Cocitation clusters:** 1. Wang C (2004), Tanaka N (1982), Martin A (1977); 2. Garcia D (1989), Larsen M (2002), Costa F (1991); 3. Chen F (1989), Tanaka J (2005), Li E (1994)

**Keywords clusters:** 1. socioemotional wealth, export performance, internationalisation; 2. organizational learning, innovation, subsidiaries; 3. entry mode, institutional theory, emerging markets

### Research-front clusters (bibliographic coupling)

|   cluster |   documents | years     |   median_year | top_keywords                                                                                                                                                             | most_central                                                                         | most_cited                                                                        |
|----------:|------------:|:----------|--------------:|:-------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:-------------------------------------------------------------------------------------|:----------------------------------------------------------------------------------|
|         1 |          50 | 2008–2025 |          2015 | organizational learning; innovation; subsidiaries; absorptive capacity; knowledge transfer; artificial intelligence; export performance; internationalisation            | Wang N (2013); Yang P (2011); Larsen P (2013); Hansen D (2013); Olsen D (2011)       | Martin H (2010); Martin M (2016); Chen P (2010); Yang P (2011); Dabic K (2012)    |
|         2 |          50 | 2008–2025 |          2016 | institutional theory; entry mode; foreign direct investment; emerging markets; institutional distance; socioemotional wealth; small and medium enterprises; subsidiaries | Singh F (2021); Alon F (2010); Costa F (2022); Kumar M (2009); Wang K (2012)         | Kumar M (2009); Tanaka L (2010); Larsen K (2008); Nilsen L (2012); Olsen G (2014) |
|         3 |          50 | 2008–2025 |          2017 | socioemotional wealth; export performance; internationalisation; small and medium enterprises; family firms; digitalization; family business; emerging markets           | Rossi M (2011); Larsen P (2015); Andersen C (2020); Hansen A (2010); Garcia P (2018) | Dabic A (2010); Nilsen G (2014); Wang P (2009); Wang J (2013); Olsen K (2008)     |

### Which knowledge bases each research front draws on

|   coupling_cluster |   cocitation_1 |   cocitation_2 |   cocitation_3 |
|-------------------:|---------------:|---------------:|---------------:|
|                  1 |             49 |            503 |             51 |
|                  2 |            508 |             45 |             55 |
|                  3 |             57 |             43 |            516 |

## 3. Next: content analysis

1. Open `coding_sheet.xlsx`: one tab per research-front cluster, most central papers first.
2. Read and code every document (theories, methods, context, findings...). Separate multiple values with `;`.
3. Run `bibnim integrate corpus.jsonl coding_sheet.xlsx` to build the integrative-analysis workbook with theory prevalence, cross-cluster theories and emerging concepts.
