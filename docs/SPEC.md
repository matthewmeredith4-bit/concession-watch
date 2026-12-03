> **Historical.** This is the original build document, from when the project lived in `fda-decisions-build` as `shortage_watch/`. The project is parked; see README.md for the current layout.

# Shortage Watch: specification

Project 3 in Matt Meredith's portfolio (after FDA Decision Edge and UK Access Scorecard). Chosen 16 Nov 2026 with defaults; Matt is not reviewing until the findings Doc is ready.

## 1. Who and why
Matt is a QUB Biological Sciences student on a regulatory affairs placement at Takeda UK, from Belfast, aiming at consulting, health policy and pharma strategy. This is his social-good build, meant for competitions (Hult Prize, Imperial IGHI Health Innovation Prize, Map the System, One Young World, UnLtd, QUB What's the Big Idea), for pharmacy and NHS audiences, and to show an operations/supply-chain angle that consultancies value.

Question: can free public data warn, one to three months ahead, which generic medicines in England are about to go short (proxied by a DHSC price concession), and what has the concession system cost the NHS?

Context to re-verify: concessions hit record levels in 2026 (over 250 in July 2026, per The Pharmaceutical Journal). WaveData (a commercial firm) has analysed price-drop triggers using its private market-price data; the gap is a free, public-data, product-level early-warning list.

## 2. Rules
- Public data only; nothing from Takeda. Flag and exclude Takeda-family products from everything published (config/exclusions.yaml at repo root; test that fails on leakage).
- Free sources only, respect terms, cache everything (pipeline/http.py), max 1 request/second per host. Do not bypass bot protection (OpenPrescribing returns a challenge page to scripts: do not work around it; use its underlying public sources instead).
- Never contact anyone, post, email or file an FOI: drafts only.
- Never invent data. Blank plus reason code.
- No clinical advice. The output is a supply-risk signal for planners, not guidance to patients.
- Questions for Matt only in the findings Doc's "Decide here", each with a default; otherwise decide, log in ../DECISIONS.md and continue.

## 3. Data (checked 16 Nov 2026 unless marked)
| Data | Source | Status |
| --- | --- | --- |
| Monthly price concessions (product, pack, concession price), 2012–now | CPE price concessions page and archive: https://cpe.org.uk/funding-and-reimbursement/reimbursement/price-concessions/archive/ | 200; archive covers 2012–2026 |
| Drug Tariff Part VIIIA prices and categories (A, C, M), monthly | NHSBSA Drug Tariff pages (https://www.nhsbsa.nhs.uk/pharmacies-gp-practices-and-appliance-contractors/drug-tariff) and its archive files | 200; locate the historical monthly Part VIIIA files in Phase 1 |
| Prescribing volume and cost by product | NHSBSA English Prescribing Dataset (https://opendata.nhsbsa.net/dataset/english-prescribing-data-epd) or Prescription Cost Analysis | 200; use national monthly totals, not practice-level, to keep it light |
| Number of UK licence holders per product (competition) | MHRA Products (products.mhra.gov.uk) | to check |
| Supply disruption alerts, Serious Shortage Protocols | GOV.UK / NHSBSA SSP list; SPS public pages | to check; SPS tool may need login (then skip) |
| International signals | openFDA drug shortages API (200), EMA shortages catalogue (rate-limited 429: back off) | optional features |
| Northern Ireland | BSO NI Drug Tariff / NI concessions | to check; NI angle for posts if available |

## 4. Unit and target
Unit: product-pack (Drug Tariff VMPP) by month. Target: a concession is granted for that pack in month t+1 (main) and within t+1..t+3 (secondary). Features use only data published before month t+1 begins (no look-ahead; assert it in code, include a shuffled-date canary test).

Candidate features: Tariff price level and change over 1/3/6/12 months; price as a share of the originator brand price (WaveData's 1–7% band, to be tested not assumed); Category M vs A vs C; previous concessions (count, months since last); licence-holder count; prescribing volume and trend; international shortage flags for the same molecule; seasonality.

## 5. Model and evaluation
- Baselines first: "conceded last month" persistence and "ever conceded in last 12 months". The model must beat them to be worth showing.
- Then a regularised logistic regression and a gradient-boosted model (scikit-learn). Time-split: train to end-2022, validate 2023–2024, hold out 2025–2026 scored once (log the commit hash before scoring).
- Report precision at top 20 and top 50 per month, AUC-PR, calibration, and lead time. Show where it fails.
- Cost estimate: excess cost of concessions (concession price minus Tariff price, times volume) by year, with method and caveats; compare with published figures (CCA, Nuffield/others) as a sanity check.

## 6. Phases and exit checks
1. Sources and data audit: confirm every source, find the historical Drug Tariff and concession archives, write ../SOURCES.md. Exit: each source has status, format, date range, and a sample parsed.
2. Panel: build `data/panel.parquet` (pack × month, 2014–now) joining Tariff, concessions, volume, licence holders. Exit: `reports/P2_panel.md` with row counts, join rates by year (target ≥ 90% of concessions matched to a Tariff pack), and hand-checks of 20 random matches.
3. Model and back-test as section 5. Exit: `reports/P3_model.md`; holdout scored once.
4. Independent checker (Agent subagent, model opus, not shown the builder's notes): re-derive 30 random panel rows from sources; check look-ahead; recompute headline cost numbers; run at least three searches for an existing free public early-warning tool and say how this differs; confirm Takeda exclusion. Exit: `reports/P4_check.md`, error rate under 5% or fixed.
5. Findings Doc (Claude Doc "Shortage Watch: findings (draft for Matt)"): six-line summary, headline numbers, three findings with evidence, the current top-20 watchlist (as a supply-risk signal, with caveats), cost of concessions, red-team section (how a pharmacy-economics expert and a generics manufacturer would attack it), competition angle (one paragraph on how this becomes a Hult/IGHI entry and who it helps), "Decide here" (max 3 questions with defaults). Record its link in progress.json.
6. Dashboard and drafts: static single-page site in `shortage_watch/site/` (Jinja2 + ECharts via CDN; load the frontend-design skill first): this month's watchlist, a product page view with price and concession history, back-test performance, cost chart, method and sources, as-of date, banner "Independent student research using public data. Not clinical or purchasing advice." Publish as a PRIVATE Claude artifact; record the link. Add `src/update.py` monthly refresh. Drafts (in the findings Doc): three LinkedIn posts, a one-page competition pitch, a one-page outreach note for pharmacy bodies (CPE, NPA, RPS) and academics. Nothing posted or sent.
7. Lessons: write `reports/LESSONS.md` (what worked, what wasted time, data or method lessons, what would make the next project better). Then set progress.json complete.

## 7. Definition of done
Matt can open the findings Doc and the dashboard and understand the result in five minutes; progress.json complete; reports/FINAL.md lists links and known gaps.
