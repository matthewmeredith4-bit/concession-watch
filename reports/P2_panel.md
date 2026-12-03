# Phase 2 report: the panel

Run of 16 Nov 2026. Numbers come from `python -m shortage_watch.src.p2_report` (`data/audit/p2_metrics.json`).

## What was built
- `data/stage/tariff.parquet`: 90 monthly Drug Tariff Part VIIIA files, 336,993 pack-months (`src/p2_tariff.py`).
- `data/stage/concessions.parquet`: 12,299 concession lines, Jan 2014 – Oct 2026 (`src/p2_concessions.py`).
- `data/stage/volume_family.parquet`: national monthly items, quantity and cost by presentation, EPD 2014–2020 and PCA 2021 – Aug 2026 (`src/p2_volume.py`; the full 3.3 million-row table is rebuilt from the API and not committed).
- `data/stage/pack_dim.parquet`: one row per pack with BNF code, molecule, supplier counts and the Takeda-family flag.
- `data/panel.parquet`: **487,512 rows, 4,678 packs, 155 months** (2014-01 to 2026-11), one row per pack per month (`src/p2_panel.py`).
- `src/takeda.py`, `config/exclusions_uk.yaml`, and 11 passing tests, including the leakage test.

## How a month's rows are chosen
| Kind of month | Rows | Packs included | Price | Category |
| --- | --- | --- | --- | --- |
| Real Tariff file (Oct 2019 on, 4 months of 2015) | 336,993 | every pack in the file | Tariff price | from the file |
| No file, between two files (Jan 2016 – Sep 2019, parts of 2015) | 113,097 | packs in both the file before and the file after | implied from prescribing data, non-concession months only | kept only if the same in both files |
| No file, before the first (Jan 2014 – Apr 2015) | 37,408 | packs in the May 2015 file | as above | May 2015 category, flagged |
| Concession for a pack not otherwise present | 14 | that pack | blank | blank |

`spine_source`, `price_source` and `category_source` record which rule applied to each row; every blank has a reason code.

## Rows by year
| Year | Rows | Packs | Rows with a concession |
| --- | --- | --- | --- |
| 2014 | 28,062 | 2,339 | 174 |
| 2015 | 28,187 | 2,446 | 187 |
| 2016 | 27,663 | 2,307 | 255 |
| 2017 | 27,663 | 2,307 | 582 |
| 2018 | 27,660 | 2,305 | 695 |
| 2019 | 32,201 | 3,843 | 737 |
| 2020 | 46,505 | 3,981 | 641 |
| 2021 | 46,882 | 3,997 | 546 |
| 2022 | 47,306 | 4,027 | 1,496 |
| 2023 | 46,362 | 3,982 | 1,796 |
| 2024 | 45,582 | 3,912 | 1,700 |
| 2025 | 44,321 | 3,876 | 1,243 |
| 2026 | 39,118 | 3,649 | 2,206 |

## Join rates: concessions matched to a Tariff pack (target at least 90%)
| Year | Concession lines | Given a pack code | Matched to a panel pack in that month |
| --- | --- | --- | --- |
| 2014 | 182 | 95.6% | 92.3% |
| 2015 | 191 | 97.9% | 96.9% |
| 2016 | 258 | 98.8% | 97.7% |
| 2017 | 588 | 99.0% | 98.5% |
| 2018 | 713 | 97.5% | 97.5% |
| 2019 | 739 | 99.7% | 99.7% |
| 2020 | 641 | 100.0% | 100.0% |
| 2021 | 546 | 100.0% | 100.0% |
| 2022 | 1,496 | 100.0% | 100.0% |
| 2023 | 1,796 | 100.0% | 100.0% |
| 2024 | 1,700 | 100.0% | 100.0% |
| 2025 | 1,243 | 100.0% | 100.0% |
| 2026 | 2,206 | 100.0% | 100.0% |

**Exit target met in every year** (lowest: 2014 at 92.3%). In months with a real Tariff file the match rate is 99.99% (1 unmatched line: Flecanide 50mg tablets, a misspelling in the 2015 source).
2020 onwards the code comes from CPE's own spreadsheet. 2014–2019 lines were matched by exact normalised name and pack size, with a few fixed respellings (mcg to microgram, "100/25mg" to "100mg/25mg", 0.5mg to 500microgram, seven renamings); no fuzzy matching. 41 lines (29 products) stay unmatched with reason `no_exact_name_pack_match`.

## Hand-check of 20 random matches
12 name-matched lines from 2014–2019 and 8 coded lines from 2020 on, drawn with a fixed seed (`data/audit/p2_handcheck_sample.csv`). Checked by reading the CPE wording against the pack's Tariff name and dm+d pack description: **20 of 20 agree on product, strength, form and pack size.** In the 8 with a real Tariff price, the concession price is above the Tariff price, as it must be.

| Month | CPE line | Pack | Matched pack (dm+d) | Method |
| --- | --- | --- | --- | --- |
| 2014-01 | Gabapentin 100mg capsules | 100 | Gabapentin 100mg 100 capsules | name_pack_cpe |
| 2019-06 | Carvedilol 3.125mg tablets | 28 | Carvedilol 3.125mg 28 tablets | name_pack_cpe |
| 2015-09 | Diclofenac Sodium 50mg gastro-resistant tablets | 28 | Diclofenac sodium 50mg gastro-resistant 28 tablets | name_pack_cpe |
| 2016-08 | Amitriptyline 50mg tablets | 28 | Amitriptyline 50mg 28 tablets | name_pack_cpe |
| 2017-12 | Pregabalin 225mg capsules | 56 | Pregabalin 225mg 56 capsules | name_pack_cpe |
| 2018-05 | Lamotrigine 200mg tablets | 56 | Lamotrigine 200mg 56 tablets | name_pack_cpe |
| 2018-03 | Lacidipine 4mg tablets | 28 | Lacidipine 4mg 28 tablets | name_pack_cpe |
| 2019-01 | Topiramate 50mg tablets | 60 | Topiramate 50mg 60 tablets | name_pack_cpe |
| 2017-11 | Zolmitriptan 2.5mg tablets | 6 | Zolmitriptan 2.5mg 6 tablets | name_pack_cpe |
| 2014-12 | Co-amilofruse 5/40 tablets | 28 | Co-amilofruse 5mg/40mg 28 tablets | name_pack_cpe_respelled |
| 2016-12 | Valsartan 160mg capsules | 28 | Valsartan 160mg 28 capsules | name_pack_cpe |
| 2019-04 | Metoprolol 50mg tablets | 28 | Metoprolol 50mg 28 tablets | name_pack_cpe |
| 2020-01 | Fluoxetine 10mg capsules | 30.0 | Fluoxetine 10mg 30 capsules | code |
| 2026-06 | Azathioprine 50mg tablets | 56.0 | Azathioprine 50mg 56 tablets | code |
| 2021-12 | Ropinirole 1mg tablets | 84.0 | Ropinirole 1mg 84 tablets | code |
| 2022-07 | Clarithromycin 250mg/5ml oral suspension | 70.0 | Clarithromycin 250mg/5ml oral 70 mls | code |
| 2023-12 | Carvedilol 6.25mg tablets | 28.0 | Carvedilol 6.25mg 28 tablets | code |
| 2024-07 | Fluticasone 400microgram/unit dose nasal drops | 30.0 | Fluticasone 400microgram/unit dose nasal 30 unit doses | code |
| 2024-04 | Sodium chloride 0.9% nebuliser liquid 2.5ml unit dose ampoules | 20.0 | Sodium chloride 0.9% nebuliser liquid 2.5ml unit dose 20 unit doses | code |
| 2025-11 | Fenofibrate micronised 67mg capsules | 90.0 | Fenofibrate micronised 67mg 90 capsules | code |

## Coverage per field (share of rows filled)
| Field | All | Jan 2014 – Sep 2019 | Oct 2019 on |
| --- | --- | --- | --- |
| Price (Tariff, or stand-in) | 99.0% | 96.8% | 100.0% |
| Price from a real Tariff file | 69.1% | 5.9% | 100.0% |
| Category | 97.6% | 92.7% | 100.0% |
| BNF code (link to prescribing) | 99.9% | 99.9% | 99.9% |
| Prescribing volume, generic presentation | 71.8% | 98.2% | 58.9% |
| Prescribing volume, generic plus brands | 94.2% | 98.3% | 92.2% |
| Supplier count (2026 snapshot) | 99.9% | 99.9% | 99.9% |
| Target: concession next month | 98.6% | 100.0% | 97.8% |
| Target: concession within 3 months | 97.1% | 100.0% | 95.7% |

Generic-presentation volume is low after 2019 because most Category C packs are prescribed by brand; the family measure covers them. Volume is blank for Sep – Nov 2026 because PCA is published to Aug 2026. Targets are blank only where the next month(s) are not yet in the concession archive.

Reason codes: `no_tariff_file_and_paid_price_is_concession_price` 2,408; `no_tariff_file_and_no_prescribing` 2,576; `no_tariff_file_and_no_bnf_map` 101; `pack_not_in_tariff_file_that_month` 14; `category_differs_between_bracketing_files` 11,738; `no_prescribing_recorded` 126,239; `no_bnf_map` 500; `volume_not_yet_published` 10,599; `vmpp_not_in_bnf_snomed_map` 500.

## Finding: what the prescribing data's price actually is
Price per pack implied by prescribing data (cost ÷ quantity × pack size) against the real Tariff price, in months that have both:

| Data | Months | Rows | Median ratio | Within 2% | Within 10% |
| --- | --- | --- | --- | --- | --- |
| EPD | no concession | 47,829 | 1.00 | 86.3% | 92.1% |
| EPD | no concession, Category M | 11,153 | 1.00 | 94.8% | 99.0% |
| EPD | no concession, Category A | 9,553 | 1.00 | 87.2% | 96.3% |
| EPD | no concession, Category C | 27,123 | 1.00 | 82.5% | 87.8% |
| EPD | concession month | 853 | 1.72 | 0.5% | 6.0% |
| PCA | no concession | 107,803 | 1.00 | 89.5% | 94.7% |
| PCA | no concession, Category M | 36,139 | 1.00 | 97.4% | 99.2% |
| PCA | no concession, Category A | 32,452 | 1.00 | 86.2% | 96.0% |
| PCA | no concession, Category C | 39,152 | 1.00 | 84.9% | 89.6% |
| PCA | concession month | 8,399 | 1.35 | 2.3% | 17.7% |

- In ordinary months the implied price is the Tariff price (Category M: within 2% for 95–97% of rows), so it is a fair stand-in for the missing 2014–2019 Tariff files.
- In concession months it is the **concession** price: closer to the concession than to the Tariff price in 99% (EPD) and 99% (PCA) of rows. So the stand-in is used only in non-concession months (the 2,408 older concession-month rows have a blank price with a reason), and the same-month implied price must never be a model feature: it reveals the outcome.
- Useful for the cost estimate: published prescribing cost already includes the concession uplift, which gives a second way to compute excess cost.

Other sanity checks: every one of the 9,850 concession rows with a real Tariff price has the concession above it (median 1.36 times).

## Takeda-family exclusion
119 packs (13,831 rows) are flagged `takeda_family` and kept in the data: 90 by name (repo list plus the UK supplement `config/exclusions_uk.yaml`, all entries marked for Matt's review), 29 because dm+d lists a Takeda-family company as a supplier of the same presentation. 312 of 12,258 concession rows are flagged. `takeda.publishable()` is the only route to outputs and `tests/test_p2.py` fails if a flagged name gets through.

## Exit check: passed
Report written, row counts and join rates by year given, join target met in every year, 20 hand-checks clean.

## Open issues for Phase 3
1. **Real Tariff prices and categories start in Oct 2019.** Earlier rows use a stand-in price, a survivor-biased pack list (packs present in later files) and, for 7% of rows, no category. The spec's split (train to end-2022) should be run two ways: all rows from 2014, and real-Tariff rows only (Oct 2019 on); report both.
2. **Publication lag.** Volume for month t is published about two to three months later, and the stand-in price comes from the same data. Features must lag them (the panel stores values by the month they describe, not the month they were published).
3. **Supplier count is a 2026 snapshot** (look-ahead for back-tests): description only unless a dated source is found.
4. **CPE's two publications differ slightly** from 2020 on (35 lines only in the HTML, 42 only in the spreadsheet, of 9,628); the spreadsheet is used.
5. **No within-month timing**: the archive gives the final list per month, not the date each concession was announced.
6. Category M quarterly files (Apr – Sep 2019) are not yet used; they could recover Category M membership for six more months.
7. Originator brand price (for the 1–7% band test) is not yet a column; `volume_family.parquet` holds the branded presentations needed to derive it.

## Assumptions
- A pack in the Tariff files on both sides of a gap was in the Tariff throughout the gap.
- National EPD and PCA totals are comparable enough to chain at Jan 2021 (EPD counts prescribing in England, PCA dispensing in England).
- A concession line is matched to one pack; the same product in another pack size is a different row.
