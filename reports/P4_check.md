# Phase 4 report: independent check

Run of 16 Nov 2026. The checker was a separate agent (model: opus) that did not build the data. It was given the panel, a column list and the source addresses, and was told not to read the reports, decision log, source notes or audit files. It drew its own sample, wrote its own scripts and re-fetched from the sources. Its working notes name the Takeda-family products it tested, so they are kept out of the repository (`logs/checker/`, not committed); this report carries the findings.

## Result
| Check | Verdict | Key numbers |
| --- | --- | --- |
| 1. Re-derive 30 random panel rows from sources | Pass | **0 wrong of 221 fields checked (0.0%; 95% upper bound about 1.4%)**. Seed 20261116. |
| 2. Look-ahead | Pass, with concerns | Corrupting all data after a cut-off, at 4 cut-offs, changed no feature; boundaries are tight. No overlap of target months between train, validation and holdout. Holdout scores reproduce exactly. |
| 3. Headline cost numbers | Pass | Every month Oct 2019 – Aug 2026 matches to rounding. Apr 2020 £27.40m, Aug 2022 £28.65m. |
| 4. Existing free public early-warning tool | Pass | 5 searches; none found that forecasts concessions at pack level. |
| 5. Takeda exclusion | Concern, now fixed | All 90 pattern matches flagged, no flagged product in any output; but coverage gaps and a blind spot in the leak detector. |

**Exit check: passed.** Error rate 0.0%, under the 5% limit, and the three must-fix items are fixed (below).

## 1. Re-derived rows
30 rows: 10 concessions from 2020 on, 5 concessions from 2014–2019, 10 non-concession rows from real Tariff files, 5 rows with prescribing volume. Tariff price and category, concession and concession price, next-month target, and items, quantity and cost were checked against the NHSBSA files, the CPE archive and the NHSBSA API. No discrepancy. Beyond the sample: all 9,628 concessions from 2020 match the CPE spreadsheet, and the next-month target agrees on 309,010 of 309,010 rows.

Concerns raised:
- 41 of 2,671 pre-2020 concession lines (1.5%) are not in the panel. Known: these are the lines with no exact name-and-pack match (Phase 2 report).
- Nov 2026 rows read "no concession" although the November list does not exist yet. **Fixed:** new column `concession_list_published` marks months whose list is in the archive.

## 2. Look-ahead
The claim tested: features for month t use concession lists to t, Tariff files to t+1 and prescribing data to t−3. The checker's own corruption test confirmed it. The holdout file was first committed after commit `ab527df`, which it names, and no model or feature code has changed since.

Concerns raised (none changes a number; all go to the findings Doc's caveats):
- Labels for the three-month target reach two months into the next block, so the secondary result is slightly optimistic at block edges. The main (next-month) result is unaffected.
- `features.parquet` is rebuilt, not committed, and was outside the "commit before scoring" check. It is a pure function of the committed panel and code.
- Month t's concession list is only final a few days into t+1. The strict-timing variant in the Phase 3 report covers this.
- The Apr–Aug 2020 Tariff files on NHSBSA are revised versions, so those months may differ slightly from what was first published.

## 3. Cost
Independent recomputation from the panel reproduces the builder's monthly series exactly. Two labelling faults found, **both fixed in the Phase 3 report**: financial year 2019/20 mixed estimated and real-Tariff months (£103m in total, of which £55m is Oct 2019 – Mar 2020 on real prices), and 2026/27 covers April to August only.

Checker's view on bias: as gross extra reimbursement the figure is slightly low (the paid-cost cross-check is 2–13% higher, and excluded Takeda-family packs would add about £17m over the period); as net cost to the NHS it is high, because discount and later clawback through Category M are not deducted.

## 4. Prior art
I ran 5 web searches with the WebSearch tool. What exists:

| Resource | Free and public? | Predicts or reports? |
|---|---|---|
| OpenPrescribing (Bennett Institute) price concession calculator and alerts (2018–19; method changed Jul 2024); "explore Drug Tariff and out of stock medicines back to 2010" tool | Yes | Reports only: estimates the cost of concessions already granted and alerts on current-month concessions. No forecasting. |
| CPE price concessions pages and archive; CPE medicine shortages page | Yes | Reports only: current and historical lists. |
| SPS Medicines Supply Tool (NHS Specialist Pharmacy Service) | Free, but needs NHS/SPS registration and login | Reports current and anticipated supply issues notified by DHSC and manufacturers, with expected resupply dates. The forward view comes from manufacturer notifications, not a statistical prediction. Not openly public. |
| WaveData (concession statistics, "Do Concessions Come in Cycles?", commercial bulletins such as the Apr 2026 "increase in price concessions suggests shortages") | Commercial subscription; some articles are free | Market price intelligence and analysis. Public pages show no free product-level next-month forecast. |
| Pharmaceutical Journal analyses (concession cost trends; "Does the big increase in concessions indicate shortages?") | Free articles | Reporting only. |
| Academic: "Predicting drug shortages using pharmacy data and machine learning" (PMC10009839) | Open access | Predicts shortages from pharmacy purchasing data. As far as I could tell from the search result it is not set in the UK and not about concessions; I did not confirm the setting. |
| Posit Shiny contest app "UK Generic Pharmaceutical Shortages" | Free | Descriptive, built on concession data. |

I found no free public tool that forecasts UK price concessions at pack level for next month.

**How a free public-data watchlist would differ.** It would rank every Part VIIIA pack each month by the probability of a concession next month, using only public data: concession history, the next month's Drug Tariff and lagged prescribing. It would publish that list openly with a back-tested hit rate. Existing free tools report concessions after DHSC grants them, while SPS's forward view depends on manufacturer notifications and sits behind a login. Its limit should be stated plainly: most of its accuracy comes from persistence. On the holdout, onset precision at top 20 is 0.17, against a base rate of 0.043.

Sources: https://www.bennett.ox.ac.uk/blog/2018/12/price-concessions-calculator-a-new-feature-on-openprescribing/ ; https://www.bennett.ox.ac.uk/blog/2019/02/nhs-price-concession-alerts-a-new-feature-on-openprescribing/ ; https://www.bennett.ox.ac.uk/blog/2024/07/changes-to-how-we-estimate-the-financial-impact-of-price-concessions-on-the-nhs/ ; https://www.sps.nhs.uk/wp-content/uploads/2025/10/SPS-resource-poster_SupplyTool.pdf ; https://cpe.org.uk/dispensing-and-supply/supply-chain/medicine-shortages/ ; https://www.wavedata.co.uk/concessions-granted-by-year-and-by-category/ ; https://www.wavedata.co.uk/?p=5048 ; https://pharmaceutical-journal.com/article/feature/does-the-big-increase-in-drug-price-concessions-indicate-medicines-shortages ; https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10009839/ ; https://forum.posit.co/t/uk-generic-pharmaceutical-shortages-shiny-contest-submission/104643

Verdict: pass. Novelty is plausible for a free next-month pack-level forecast. Existing tools report rather than predict.

## 5. Takeda exclusion
- Every pack matching the two pattern files is flagged; 16 tests pass; no flagged product appears in the audit files, reports or saved scores.
- **Gap 1, fixed:** the dm+d supplier rule had flagged only some packs of two product groups with a Takeda-family brand. The UK supplement now drops both molecules entirely, plus the UK spelling of one brand. Flagged packs went from 119 to 151 (321 of 12,258 concession rows). All supplement entries remain marked for Matt's review.
- **Gap 2, fixed:** the leak detector matched name patterns only, so a product flagged by the supplier rule could have slipped through. It now also checks the exact names and codes of every flagged pack, and a new test scans every report, audit file and the published score file. That test immediately caught one flagged product named in a Phase 1 audit sample, which was removed.
- The checker also suggested reviewing two partly flagged molecules and adding further brand names that are not in the panel today. Left for Matt (the list errs on the side of excluding).

Effect on results: the holdout was **not** refitted or rescored. The saved scores were filtered to drop the 29 newly flagged packs with scores (603 of 77,908 rows): AUC-PR 0.823, top 20 right 99%, new-only top 20 right 17%, new-only top 50 right 12%; unchanged to the precision reported. Cost figures were recomputed with the wider exclusion. `data/stage/holdout_scores_published.parquet` is the filtered score file to use for anything shown.

## Still open
- Human review of `config/exclusions_uk.yaml` (goes in the findings Doc's "Decide here").
- The four timing caveats in section 2 to be stated in the findings Doc.

## Checker's "should fix" list and what was done
| Suggestion | Status |
| --- | --- |
| Mark months after the last concession list as unknown | Done (`concession_list_published`) |
| Describe cost as gross extra reimbursement; show the paid-cost cross-check | Done in the Phase 3 report |
| Fix a wrong test-file reference in `takeda.py` | Done |
| Three-month target: drop the last two months of each fitting block and re-report | Not done: would mean rescoring the holdout. Stated as a caveat; next-month result unaffected |
| Add a hash of the feature file to the pre-scoring check | Not done: holdout already scored. For a future project |
| Make strict timing the headline, or show both | Both are shown on validation; the findings Doc will state the day 1–3 timing |
| Record which Tariff file version is used per month | `source_url` is stored per month in `data/stage/tariff.parquet`; the 2020 revisions are a stated caveat |
| Recover the 41 unmatched 2014–2019 lines | Not done: no exact match exists; documented as a 1.5% undercount for those years |
| Route holdout output through `publishable()` | Covered by the new output-scanning test and the filtered score file |
