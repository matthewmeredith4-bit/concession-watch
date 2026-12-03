# Phase 5 report: findings Doc

Run of 17 Nov 2026 (run 2).

## What was built
- Findings Doc "Shortage Watch: findings (draft for Matt)": https://claude.ai/artifact/DCjPGXnVEC3k3XZPbiTeFV (private). Sections: summary (six lines), headline numbers, three findings, watchlist for November 2026, cost of concessions, red team (pharmacy-economics expert, generics manufacturer), competition angle, Decide here (3 questions with defaults), method, caveats and sources.
- `src/p5_watchlist.py` → `data/audit/p5_watchlist.json`: chosen boosted settings refitted on all labelled months (feature months Oct 2019 – Sep 2026, 309,203 rows), scoring Oct 2026 for Nov 2026 through `takeda.publishable()`.
- `src/p5_findings.py` → `data/audit/p5_findings.json`: descriptive rates behind findings 2 and 3.

## Measured
- Packs scored: 3,401 (240 on concession in Oct 2026, 3,161 not). Expected concessions in Nov 2026: 256 (216 rollovers, 40 new).
- Top-20 new-only list: modelled chances 17% to 31%, summing to 4.2 expected hits. 19 of the 20 came off concession in October; none has a November Tariff price change.
- New-concession rate by published Tariff change for next month: cut ≥20% 8.7%; cut 5–20% 4.6%; within 5% 0.5%; rise 5–20% 1.2%; rise ≥20% 1.6% (299,886 pack-months not on concession).
- By time since last concession: last month 13.2%; 2–3 months 6.0%; 4–12 months 2.8%; over a year 2.6%; never 0.4%.
- By category: M 3.4%, A 0.7%, C 0.1%.
- WaveData band (generic at 1–7% of brand price): 2.7% a month, against 3.0% (7–20%) and 2.8% (20–50%); brand price known for 71% of rows. The band does not stand out.
- Concentration: 908 of 4,387 packs ever conceded since Oct 2019; the top 100 packs hold 31% of concession-months. Concessions per month: 44 (2021), 123 (2022), 145 (2023), 140 (2024), 99 (2025), 212 (Jan–Sep 2026).

## Open issues
- CPE returned HTTP 403 to the project client on 17 Nov (fine on 16 Nov). Not worked around. No part-month check of the November list was possible; `p5_watchlist.py` records the status and will do the check when the page is readable.
- The Doc's cost section is a table, not a chart; charts go in the Phase 6 dashboard.
- Drafts (posts, pitch, outreach note) are Phase 6 and will be appended to the Doc.
- Doc comments addressed to Claude do not reach these scheduled runs; a later run should read the Doc's "Your decision" cells and comments before the drafts are written.

## Assumptions
- Tariff price shown in the watchlist is the October price; no listed pack changes price in November.
- "Category M prices are reset in January, April, July and October" is stated from the pattern of price changes in the panel.

## Exit check: passed
Doc exists with every section the spec lists, at most three questions each with a default, link recorded in `progress.json`.
