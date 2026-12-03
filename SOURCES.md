# Concession Watch: sources

(Shortage Watch until 23 Nov 2026.) The tables below are as checked on 16 Nov 2026; the section "Re-checked 24 Nov 2026" at the end is newer where they differ.

Checked 16 Nov 2026 by `python -m shortage_watch.src.p1_audit`; machine-readable results and one parsed sample per source are in `data/audit/p1_samples.json`. All fetching goes through `src/fetch.py` (cached, 1 request/second per host). Readers are in `src/sources.py`.

## Core sources (used for the panel)

| # | Data | Where | Status | Format | Date range | Key | Catches |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Price concessions, with pack codes | CPE archive spreadsheet, linked from https://cpe.org.uk/funding-and-reimbursement/reimbursement/price-concessions/archive/ (file name changes monthly; the reader finds the link) | OK | xlsx, 9,628 rows | Jan 2020 – Oct 2026 (82 months) | VMPP SNOMED code, none missing; 942 distinct packs | Final monthly prices only: no announcement date within the month, so "granted late in month" is not visible here. |
| 2 | Price concessions, older years | Same page, HTML tables | OK | HTML, 12,298 rows | Jan 2014 – Oct 2026 (154 months) | Drug name + pack size only (no codes) | 2014–2019 must be matched to packs by name and pack size. Row counts differ slightly from the spreadsheet in 2022–2024 and 2026 (e.g. 2024: 1,691 vs 1,700): reconcile in Phase 2. The page has 2012–2013 headings but no parsable tables for them; the panel starts in 2014 so they are not needed. |
| 3 | Drug Tariff Part VIIIA (price, category) | NHSBSA Part VIII page https://www.nhsbsa.nhs.uk/pharmacies-gp-practices-and-appliance-contractors/drug-tariff/drug-tariff-part-viii | OK | csv from Jun 2021, xlsx before | Continuous Oct 2019 – Nov 2026 (86 months); plus May, Jun, Jul, Dec 2015 | VMPP SNOMED code (VMP code too from 2021) | Only Jun 2021 onwards is linked on the page. Oct 2019 – May 2021 and the four 2015 files are still served by NHSBSA at their original addresses, which were found through the Internet Archive's index of nhsbsa.nhs.uk (the index only; files come from NHSBSA). **No monthly Part VIIIA data file was found for 2014 – Sep 2019 apart from those four months.** Price is in pence. Latest month: 3,532 packs (A 470, C 2,424, M 619, H 19). |
| 4 | Category M price lists | Same NHSBSA page | OK | csv/xlsx | Apr 2019 – Oct 2026, 67 files (quarterly plus ad hoc) | to confirm in Phase 2 | Gives Category M membership and price a little further back than source 3, not Categories A or C. |
| 5 | Prescribing volume and cost, older | English Prescribing Dataset, https://opendata.nhsbsa.net/dataset/english-prescribing-data-epd | OK | CKAN datastore SQL API, national `GROUP BY BNF_CODE` (about 20,000 rows and 5 seconds a month) | Jan 2014 – Jun 2025 (138 months) | BNF presentation code | Practice-level files are 6 GB a month; never downloaded. Presentation level, not pack level. NIC ÷ quantity gives an implied reimbursement price per unit, the candidate stand-in for the Tariff price before Oct 2019 (to be validated on overlapping months). |
| 6 | Prescribing volume and cost, recent | Prescription Cost Analysis monthly, https://opendata.nhsbsa.net/dataset/prescription-cost-analysis-pca-monthly-data | OK | CKAN datastore SQL API, national `GROUP BY BNF_PRESENTATION_CODE` | Jan 2021 – Aug 2026 (68 months) | BNF presentation code (also SNOMED VMP code) | Queries returning more than 32,000 rows come back as a download link, not inline: keep the grouping coarse. Two to three months behind the Tariff, which matters for the no-look-ahead rule. Supplier name is blank for generically written items. |
| 7 | BNF ↔ dm+d code map, and suppliers per product | BNF SNOMED mapping, https://opendata.nhsbsa.net/dataset/bnf-snomed-mapping | OK | csv snapshot, 406,810 rows (VMP 24,043; VMPP 36,204; AMP 163,835; AMPP 182,728) | Snapshots Jun, Jul, Aug 2026 only | BNF code ↔ VMP/VMPP/AMP/AMPP SNOMED | Links Tariff packs (VMPP) to EPD/PCA presentations (BNF code). Supplier name sits in brackets at the end of 94% of AMP descriptions, giving a count of dm+d-listed suppliers per product. **Current snapshot only: using it as a feature for past months would be look-ahead.** |

## Licence-holder count (competition)

| Data | Where | Status | Notes |
| --- | --- | --- | --- |
| MHRA Products | https://products.mhra.gov.uk/ | Reachable but **not usable** | The site is a client-rendered app: served pages contain "Loading results" and no product data, and there is no documented bulk file or API. Not scraped. Replacement: count of dm+d-listed suppliers per product from source 7 (a proxy: listed in dm+d is not the same as holding a licence or actively supplying). |

## Shortage signals (optional features and context)

| Data | Where | Status | Format | Date range | Notes |
| --- | --- | --- | --- | --- | --- |
| Serious Shortage Protocols | NHSBSA, https://www.nhsbsa.nhs.uk/pharmacies-gp-practices-and-appliance-contractors/serious-shortage-protocols-ssps | OK | HTML tables, 90 SSPs | SSP01 (3 Oct 2019) – SSP089 (from 9 Sep 2026) | Product named in free text; start and end dates as text. |
| DHSC medicine supply disruption statistics | GOV.UK collection https://www.gov.uk/government/collections/medicine-supply-disruption-statistics-uk | OK | ods (3 tables) | latest release: data to June 2026 | Aggregate monthly counts of supply notifications; not product level. Context only. |
| openFDA drug shortages | https://api.fda.gov/drug/shortages.json | OK | JSON API, 1,580 records | updated 13 Nov 2026 | US shortages by generic name with posting dates; match on molecule. |
| EMA shortages catalogue | ema.europa.eu | **Blocked (HTTP 429)** on three polite attempts across the run | – | – | Optional in the spec; skipped. Retry once in a later run, do not work around. |
| SPS Medicines Supply Tool | https://www.sps.nhs.uk/home/tools/medicines-supply-tool/ | **Login required** | – | – | Skipped, as the spec directs. |
| OpenPrescribing | openprescribing.net | Not used | – | – | Serves a bot challenge to scripts; its underlying public sources (3, 5, 6, 7) are used directly. |

## Northern Ireland

| Data | Where | Status | Format | Date range | Notes |
| --- | --- | --- | --- | --- | --- |
| NI concessionary prices | BSO, https://bso.hscni.net/directorates/operations/family-practitioner-services/pharmacy/contractor-information/drug-tariff-and-related-materials/concessionary-prices/ | OK | HTML table | Current month (Nov 2026, 18 rows) and an "archive" page holding only Aug – Oct 2026 (758 rows) | Columns include the Drug Tariff price next to the concession and an "On Time / Late" flag, which England's archive lacks. Only about three months of history is public, so it is an NI angle for posts, not a model input. |
| NI Drug Tariff | BSO Drug Tariff archive (same site, `drug-tariff-2/dt-archive-2/`) | OK | PDF, 12 monthly files | Nov 2025 – Oct 2026 | Not needed for the England panel. |

## Context check
The spec quotes "over 250 concessions in July 2026" (Pharmaceutical Journal). CPE's final archive shows 226 lines for July 2026, 257 for June and 268 for September (the highest month in the archive); 2026 has 2,206 lines in ten months against 1,243 in all of 2025. The "record levels in 2026" claim holds; the exact July figure does not match the final archive and should not be quoted without re-reading the article.

## Re-checked 24 Nov 2026 (upgrade run, `src/p8_signals.py`)

| Data | Where | Status | What it gave | Catches |
| --- | --- | --- | --- | --- |
| CPE current-month concessions | https://cpe.org.uk/funding-and-reimbursement/reimbursement/price-concessions/ | OK with curl (see DECISIONS.md); 403 to the Python client | 250 lines announced for November 2026 | The page also holds cookie tables: only rows with a £ price are concession lines. robots.txt: Crawl-delay 10. |
| CPE Dispensing & Supply news listing | https://cpe.org.uk/our-latest-news-category/dispensing-and-supply/ (73 pages) | OK with curl | 608 post titles with dates; 100 "Medicine Supply Notification" posts and 127 MHRA recall or defect notices, continuous from Oct 2024 | Titles only; a subset of what DHSC issues; no history before Oct 2024, so it cannot be used in the training or validation years. Also carries dated "1st/2nd update" concession posts, which could give within-month timing later. |
| Serious Shortage Protocols | NHSBSA (as before) | OK | 90 rows, 85 with parsable dates, Oct 2019 - Sep 2026; 52 match a Drug Tariff molecule (16 molecules) | Rare. |
| DHSC medicine supply disruption statistics | https://www.gov.uk/government/collections/medicine-supply-disruption-statistics-uk | OK (ods) | Supply issue and discontinuation notifications per month, Oct 2020 - Jun 2026 (69 months) | No product names. Needs `odfpy` to read. |
| openFDA drug shortages | https://api.fda.gov/drug/shortages.json | OK | 1,581 records (1,116 current) | A snapshot: shortages resolved long ago are gone, so using it for past months is look-ahead. Mostly injections. |
| EMA shortages catalogue | https://www.ema.europa.eu/en/documents/report/shortages-output-json-report_en.json | OK (was 429 on 16 Nov) | 86 records | Mostly centrally authorised brands; snapshot. |
| SPS Medicines Supply Tool | sps.nhs.uk | Login required | Not used | - |
| OpenPrescribing | openprescribing.net | Not used | - | Serves a bot challenge; left alone. |
| Suppliers per product | BNF-SNOMED map (source 7) | As before | Count of dm+d-listed suppliers, mid-2026 | Snapshot only. Older dm+d releases need a TRUD account. |
