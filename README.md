# Concession Watch

(Shortage Watch until 23 Nov 2026)

**Status: finished and parked (3 December 2026).** No scheduled runs. Everything below still runs from this repo.

What NHS price concessions for generic medicines cost in England, which ones can be seen coming, and what the NHS could do about it. A student portfolio project by Matt Meredith (BSc Biological Sciences, Queen's University Belfast), built from public data only.

A *price concession* is a temporary higher price the NHS agrees to pay when pharmacies can't buy a generic medicine at its Drug Tariff price. It's a pricing event, not a confirmed shortage. That's why the project was renamed.

**Dashboard:** [`site/index.html`](site/index.html), a single static page. It's published with GitHub Pages when Pages is turned on for this repo (Settings → Pages → Source: GitHub Actions).

## In one minute
- **Cost:** about **£159m** of extra reimbursement from April to August 2026. That's more than the whole of 2025/26 (£156m), and the monthly rate is higher than in the 2022/23 peak year (£334m). These are gross figures, before discount and clawback.
- **Predictable part:** each month the model's top 20 warnings for packs not already on concession were right **18%** of the time in a 22-month back-test. The best simple rule got 8%, and chance gets about 1%. Most new concessions (81%) were still missed.
- **Live test, November 2026:** scored against Community Pharmacy England's complete November list. Of the 31 new concessions, the list as published on 17 Nov had **3 in its top 20 and 6 in its top 50**, in line with the back-test. The model expected about 40 new concessions and 31 came.
- **Warning signs that matter:** a published Tariff price cut, a recent concession, and a new Tariff price that doesn't cover the last concession price. Season, Serious Shortage Protocols, supply notifications and the US/EU shortage lists added nothing.
- **What the NHS could do:** four suggestions in [`reports/COST_BRIEF.md`](reports/COST_BRIEF.md).

## Where things are
| What | Where |
| --- | --- |
| Cost brief (start here) | `reports/COST_BRIEF.md` |
| Final status and links (dashboard, findings doc, one-pager) | `reports/FINAL.md` |
| Model upgrade report (24 Nov 2026) | `reports/P8_upgrade.md` |
| Phase reports, P1 to P6 | `reports/P1_sources.md` … `reports/P6_dashboard.md` |
| Lessons learned | `reports/LESSONS.md` |
| Decisions and sources | `DECISIONS.md`, `SOURCES.md` |
| Code (one module per step) | `concession_watch/` |
| Small committed audit outputs behind every number | `data/audit/` |
| Original spec and build prompt (historical) | `docs/` |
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
Running `update` with no arguments fetches fresh data from NHSBSA, CPE and others (slow, at 1 request a second). It never publishes anything.

## Honest limits
- Costs are gross. The model misses most new concessions. A concession is not a confirmed shortage.
- The "independent check" of the data was a second AI run that hadn't seen the build notes. It wasn't a human or external audit.
- Products of the Takeda family are excluded from everything shown, because the author is on placement there (`config/exclusions.yaml`, `config/exclusions_uk.yaml`).
- Not clinical or purchasing advice.

## History
The project was built from 16 Nov to 1 Dec 2026 on a branch of the private `fda-decisions-build` repo (folder `shortage_watch/`, branch `shortage-watch`). It moved here on 3 Dec 2026. The code package was renamed from `shortage_watch.src` to `concession_watch`, and the two helpers it borrowed from that repo (cached HTTP client, Takeda exclusion list) were copied into `concession_watch/common/` and `config/`. Phase reports written before the move still mention the old paths.
