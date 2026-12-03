# Phase 1 report: sources and data audit

Run of 16 Nov 2026. Detail per source is in `../SOURCES.md`; parsed samples in `../data/audit/p1_samples.json`.

## What was built
- `src/fetch.py`: the repo's cached HTTP client, held to 1 request/second per host, cache under `shortage_watch/data/raw/` (gitignored).
- `src/sources.py`: readers for the CPE concession archive (spreadsheet and HTML), monthly Part VIIIA files, Category M lists, EPD and PCA national totals through the NHSBSA SQL API, the BNF–SNOMED map, and the SSP list.
- `src/p1_audit.py`: fetches every source, parses a sample, writes the audit file. Re-runnable.
- `tests/test_p1.py`: date parsing and the rate limit (2 tests, passing).

## Measured
| Source | Range | Size |
| --- | --- | --- |
| Concessions with pack codes (CPE spreadsheet) | Jan 2020 – Oct 2026 | 9,628 lines, 942 packs |
| Concessions by name (CPE HTML) | Jan 2014 – Oct 2026 | 12,298 lines, 154 months |
| Drug Tariff Part VIIIA monthly files | Oct 2019 – Nov 2026 continuous, plus 4 months of 2015 | 90 months, about 3,500 packs a month |
| Category M lists | Apr 2019 – Oct 2026 | 67 files |
| EPD national totals | Jan 2014 – Jun 2025 | about 20,000 presentations a month |
| PCA national totals | Jan 2021 – Aug 2026 | about 20,500 presentations a month |
| BNF–SNOMED map | Aug 2026 snapshot | 406,810 rows |
| Serious Shortage Protocols | Oct 2019 – now | 90 |
| openFDA shortages | current | 1,580 records |

## Exit check: passed
Every source in the plan (docs/DESIGN.md section 3) has a status, format, date range and a parsed sample. Three are recorded as unavailable and are optional or have a stand-in: EMA (HTTP 429), SPS tool (login), MHRA Products (no bulk access; replaced by a dm+d supplier count).

## Open issues carried into Phase 2
1. **No monthly Tariff price files for 2014 – Sep 2019** (only four months of 2015). Plan: derive an implied price per unit from EPD (NIC ÷ quantity), validate it against real Tariff prices on Oct 2019 – Jun 2025, and use it only if it agrees; otherwise the panel with true Tariff prices starts in Oct 2019 and the 2014–2019 rows carry concessions and volume but a blank price with a reason code. Tariff category before Oct 2019 is known only for Category M from Apr 2019.
2. **Train/validate split.** With true prices from Oct 2019 only, "train to end-2022" leaves about three years of fully featured training data. To be decided in Phase 3 once issue 1 is measured.
3. **2014–2019 concessions have no codes** and need name-and-pack matching to Tariff packs; this is where the 90% join target is at risk.
4. **Supplier count is a 2026 snapshot**: usable for description, a look-ahead risk as a back-test feature.
5. **Volume is per presentation, not per pack**, and PCA lags the Tariff by two to three months; features must use the last month actually published.
6. Small row-count differences between the CPE spreadsheet and HTML for 2022–2024 and 2026.
7. Takeda-family flagging and the leakage test are due with the first published output (Phase 2 builds the flag).

## Assumptions
- The CPE archive's final monthly list is the record of concessions granted for that month.
- Old NHSBSA file addresses discovered through the Internet Archive index are fair to fetch from NHSBSA directly: they are public files with no access control.
