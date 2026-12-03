# Concession Watch: final status

Parked on 3 December 2026. Finished, with no open items.

## What exists
- **Dashboard:** `site/index.html`, a single static page rebuilt by `python -m concession_watch.p6_site`. It leads with the finding and the cost chart, explains what a concession is, then gives three findings, four suggestions, the November watchlist and its result, the back-test, and the method.
- **Cost brief:** `reports/COST_BRIEF.md`, a one-page summary for NHS and pharmacy readers.
- **Method reports:** `P1_sources.md` (sources), `P2_panel.md` (data), `P3_model.md` (model and back-test), `P4_check.md` (independent check), `P8_upgrade.md` (model upgrade and supply signals), `LESSONS.md`.
- **Evidence behind every number:** small JSON files in `data/audit/`.

## Timeline
- **16–17 Nov 2026:** sources checked, the 2014–2026 data built, the model fitted and back-tested, an independent check done, and the dashboard made. The November 2026 watchlist was published (privately) on 17 Nov.
- **23–24 Nov:** renamed Concession Watch (Shortage Watch until 23 Nov 2026) and reframed as an NHS cost story. All seven issues from a review on 18 Nov fixed. One new warning sign added (whether next month's Tariff price covers the last concession price). Supply signals tested; none earned a place.
- **1 Dec:** dashboard redesigned for a general audience.
- **3 Dec:** moved to its own repo and scored against CPE's complete November list:
  - 245 concessions in all. 214 of October's 245 packs came back.
  - 31 packs got a new concession (Takeda-family packs left out), against about 40 expected.
  - The list as published on 17 Nov caught 3 of the 31 in its top 20 and 6 in its top 50, in line with the back-test. The upgraded list caught 2 and 5.
  - Data: `data/audit/p9_nov_complete_check.json`.

## Known gaps
- Prescribing volume ends in August 2026, so cost figures stop there.
- Supplier counts would need a dated source to be usable in the model.
- The upgraded model's holdout score is a second look at the same held-out months.
- There has been no human or external audit.

## To pick it up again
Refresh prescribing volume (PCA data from September 2026), run `uv run python -m concession_watch.update`, and score each new month's list a month later.
