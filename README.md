# Concession Watch

(Shortage Watch until 23 Nov 2026)

**Status: finished and parked (3 December 2026).**

What NHS price concessions for generic medicines cost in England, which ones can be seen coming, and what the NHS could do about it. A portfolio project by Matt Meredith (BSc Biological Sciences, Queen's University Belfast), built from public data only.

A *price concession* is a temporary higher price the NHS agrees to pay when pharmacies can't buy a generic medicine at its Drug Tariff price. It's a pricing event, not a confirmed shortage. That's why the project was renamed.

**Dashboard:** [`site/index.html`](site/index.html), a single static page.

## In one minute
- **Cost:** about **£159m** of extra reimbursement from April to August 2026. That's more than the whole of 2025/26 (£156m), and the monthly rate is higher than in the 2022/23 peak year (£334m). These are gross figures, before discount and clawback.
- **Predictable part:** each month the model's top 20 warnings for packs not already on concession were right **18%** of the time in a 22-month back-test. The best simple rule got 8%, and chance gets about 1%. Most new concessions (81%) were still missed.
- **Live test, November 2026:** scored against Community Pharmacy England's complete November list. Of the 31 new concessions, the list as published on 17 Nov had **3 in its top 20 and 6 in its top 50**, in line with the back-test. The model expected about 40 new concessions and 31 came.
- **Warning signs that matter:** a published Tariff price cut, a recent concession, and a new Tariff price that doesn't cover the last concession price. Season, Serious Shortage Protocols, supply notifications and the US/EU shortage lists added nothing.
- **What the NHS could do:** four suggestions in [`reports/COST_BRIEF.md`](reports/COST_BRIEF.md).

## How it was built
I set the direction and used AI (Anthropic's Claude) as a tool: it wrote most of the code and ran the data work. The decisions that shaped the result were mine:
- Public data only, with my employer's products excluded throughout, because I'm on placement at Takeda.
- Renaming it and framing it as an NHS cost story rather than a shortage predictor, once it was clear the data measure pricing, not supply.
- Setting the goal for the upgrade as a clearly better model plus an account of which warning signs matter, not near-perfect prediction.
- Moving it to its own public repo and parking it.

The method choices were made during the build, for example measuring skill on *new* concessions (overall accuracy is 99% simply because most concessions roll over) and keeping the November list exactly as published. Every judgement call during the build is in [`DECISIONS.md`](DECISIONS.md), with the reason and the alternative turned down. The plan written before any data was collected is in [`docs/DESIGN.md`](docs/DESIGN.md). The independent data check in `reports/P4_check.md` was also done by AI, by a separate review that wasn't shown the build notes. It isn't a human audit.

## Where things are
| What | Where |
| --- | --- |
| Cost brief (start here) | `reports/COST_BRIEF.md` |
| Final status, timeline and known gaps | `reports/FINAL.md` |
| Method reports | `reports/P1_sources.md`, `P2_panel.md`, `P3_model.md`, `P4_check.md`, `P8_upgrade.md` |
| Lessons learned | `reports/LESSONS.md` |
| Decisions, sources, original plan | `DECISIONS.md`, `SOURCES.md`, `docs/DESIGN.md` |
| Code (one module per step) | `concession_watch/` |
| Small audit outputs behind every number | `data/audit/` |
| Tests | `tests/` |

## Run it
Needs [uv](https://docs.astral.sh/uv/) and Python 3.11.
```
uv sync
uv run pytest -q                                          # 26 tests
uv run python -m concession_watch.update --list           # the pipeline steps
uv run python -m concession_watch.update --from features  # rebuild from committed data, no network
uv run python -m concession_watch.p6_site                 # rebuild site/index.html only
```
Running `update` with no arguments fetches fresh data from NHSBSA, CPE and others (slowly, at no more than one request a second per site). It never publishes anything.

## Honest limits
- Costs are gross. The model misses most new concessions. A concession is not a confirmed shortage.
- No human or external audit has been done.
- Takeda-family products are excluded from everything shown (`config/exclusions.yaml`, `config/exclusions_uk.yaml`).
- The named watchlist is a past test result, not a live warning. Not clinical or purchasing advice.

## History
Built from 16 Nov to 3 Dec 2026, first on a branch of another project's repo (folder `shortage_watch/`) and then moved here. Method reports written before the move still mention the old folder names.
