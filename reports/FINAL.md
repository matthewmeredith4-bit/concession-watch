
## Update, 24 Nov 2026 (upgrade run)
- Renamed to Concession Watch (Matt's decision, 23 Nov 2026). Folder and branch keep the old name.
- All seven defects in the 18 Nov QA review fixed; detail in `reports/P8_upgrade.md`.
- November 2026 check done against CPE (read 24 Nov, 250 lines): 1 of the top 20 and 3 of the top 50 of the list as published; only 5 new concessions so far against about 40 expected. Shown on the dashboard.
- Upgraded model: one new input (next month's Tariff price against the last concession price). Held-out top-20 for packs not yet on concession 18% (79 of 440) against 17% (76) as first published and 16% (72) for the first model's inputs refitted on the same rows. Small gain.
- Supply signals tested: Serious Shortage Protocols, relayed Medicine Supply Notifications, supplier counts, US FDA and EMA lists, season. None earned a place; results in the report.
- New: `reports/COST_BRIEF.md`, `README.md`, `src/p8_*.py`, `tests/test_p8.py`.
- Known gaps now: volume data still ends August 2026; supplier counts need a dated source; re-run the November check when the final list is archived; the upgraded model's holdout result is a second look at the same months.

## Update, 1 Dec 2026 (portfolio polish)
- Dashboard redesigned for a general audience: finding-first headline, cost chart as the lead picture, a plain explainer of what a concession is, three findings, four suggestions, then the watchlist, the test and the method. Same data and numbers; template `site/templates/index.html.j2`. Republished to the same private link.
- One-pager (problem, approach, findings, lessons): Claude Doc "Concession Watch: one-pager", https://claude.ai/artifact/8Bf9GtTY3FTxdLm6GG1fot
- Status: finished and frozen. No scheduled runs. Open item: score the frozen November list against CPE's final November list (needs a web fetch Matt approves).
- November check (1 Dec 2026), against CPE's rolled-over list and updates 1-3 (157 lines to 25 Nov; the 27 Nov update was not read): 146 of October's 245 packs came back and 11 packs had a new concession, against about 40 expected. List as published on 17 Nov: 2 of the 11 in its top 20, 5 in its top 50. Upgraded list: 2 and 3. The 24 Nov check ("250 lines, all 240 rolled over, 5 new") was wrong and is replaced. Data: `data/audit/p9_nov_final_check.json`.

## Update, 3 Dec 2026 (moved to its own repo, final November check, parked)
- Moved out of `fda-decisions-build` (branch `shortage-watch`) into its own repo, `concession-watch`. The package is now `concession_watch/`. The cached HTTP client and Takeda exclusion list it borrowed are copied into `concession_watch/common/` and `config/exclusions.yaml`. All dependencies, including Jinja2 and odfpy, are in `pyproject.toml`. 26 tests pass.
- Final November check, against CPE's complete November 2026 list (245 lines, every update to 2 Dec, read 3 Dec through the web tool, all 245 matched to packs by exact name and pack size): 214 of October's 245 packs came back, and 31 packs had a new concession (Takeda-family packs left out), against about 40 expected. The list as published on 17 Nov had 3 of the 31 in its top 20 and 6 in its top 50. The upgraded list had 2 and 5. This replaces the 1 Dec part-month check (11 new). Data: `data/audit/p9_nov_complete_check.json`, lines in `data/audit/p9_cpe_nov_2026_final_lines.txt`.
- Dashboard (`site/index.html`) and cost brief updated with the final result. GitHub Pages workflow added (`.github/workflows/pages.yml`).
- **Status: parked.** No open items. Restarting would mean refreshing volume (PCA data from Sep 2026), re-running `update` and scoring a new month.
