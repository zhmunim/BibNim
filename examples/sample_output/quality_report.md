# Data preparation report

## Records imported

| database   |   records |
|:-----------|----------:|
| openalex   |       100 |
| wos        |       112 |
| scopus     |       135 |

## Field completeness before merging (% of records)

| field          |   openalex (n=100) |   scopus (n=135) |   wos (n=112) |
|:---------------|-------------------:|-----------------:|--------------:|
| title          |                100 |            100   |         100   |
| authors        |                100 |            100   |         100   |
| year           |                100 |            100   |         100   |
| source         |                100 |            100   |         100   |
| doi            |                100 |             94.1 |         100   |
| abstract       |                100 |            100   |         100   |
| keywords       |                100 |            100   |         100   |
| index_keywords |                100 |            100   |         100   |
| affiliations   |                100 |            100   |         100   |
| countries      |                100 |            100   |         100   |
| references     |                 95 |            100   |         100   |
| cited_by       |                100 |             99.3 |          91.1 |
| doc_type       |                100 |            100   |         100   |
| language       |                100 |            100   |         100   |

## Merged corpus: 150 unique records

Duplicate records removed: **197**, in 132 merged groups (124 matched on DOI, 8 on DOI plus title for records missing a DOI, 0 on title + first author + year only).

Uncertain pairs sent for manual review: **2**.

### Database overlap

| databases               |   records |   share_% |
|:------------------------|----------:|----------:|
| openalex + scopus + wos |        65 |      43.3 |
| scopus + wos            |        32 |      21.3 |
| openalex + scopus       |        25 |      16.7 |
| scopus                  |        13 |       8.7 |
| openalex + wos          |        10 |       6.7 |
| wos                     |         5 |       3.3 |

### Contribution of each database

| database   |   records |   unique_to_database |   share_of_corpus_% |
|:-----------|----------:|---------------------:|--------------------:|
| openalex   |       100 |                    0 |                66.7 |
| scopus     |       135 |                   13 |                90   |
| wos        |       112 |                    5 |                74.7 |

### Field completeness after merging (%)

| field          |   all (n=150) |
|:---------------|--------------:|
| title          |         100   |
| authors        |         100   |
| year           |         100   |
| source         |         100   |
| doi            |         100   |
| abstract       |         100   |
| keywords       |         100   |
| index_keywords |         100   |
| affiliations   |         100   |
| countries      |         100   |
| references     |         100   |
| cited_by       |          99.3 |
| doc_type       |         100   |
| language       |         100   |

### Citation counts across databases

| database_a   | database_b   |   records_in_both |   median_a |   median_b |   spearman_rho |
|:-------------|:-------------|------------------:|-----------:|-----------:|---------------:|
| openalex     | scopus       |                90 |         47 |       42.5 |          0.982 |
| openalex     | wos          |                75 |         51 |       41   |          0.992 |
| scopus       | wos          |                97 |         43 |       40   |          0.997 |

### Cited references

| reference_type              |   references |   share_% |
|:----------------------------|-------------:|----------:|
| DOI                         |         1496 |      79.4 |
| author-year-volume-page key |          387 |      20.6 |

## Cleaning steps

| step           | field    |   records |
|:---------------|:---------|----------:|
| document types | doc_type |       247 |
| keywords       | keywords |       195 |
| languages      | language |       100 |
| sources        | source   |       112 |
| text           | abstract |       247 |

The full list of changes is in `cleaning_audit.csv`.

## Records flagged for checking: 0
