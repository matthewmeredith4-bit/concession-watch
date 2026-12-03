# Upgrade report, 24 Nov 2026: Concession Watch

Run of 24 Nov 2026 (one-off overnight upgrade). The project was called Shortage Watch until Matt renamed it on 23 Nov 2026.
Numbers: `data/audit/p8_validation.json`, `p8_holdout.json`, `p8_findings.json`, `p8_proxy.json`, `p5_watchlist.json`.

## 1. QA defects from the 18 Nov review: all fixed
| Defect | What the code showed | Fix |
| --- | --- | --- |
| Test size 77,305 vs 77,908 | Both were real: 77,908 pack-months were scored; 29 packs (603 pack-months) were added to the Takeda-family exclusion afterwards, leaving 77,305. The headline figures used 77,305 but the calibration table still used 77,908. | Every published figure now uses the 77,305 rows (`p4_fixes.py` recomputes calibration and lead time on them); 77,908 appears once, as "scored on". Test added. |
| No pack size in names | Names came from the Tariff "medicine" field. | `pack_label()` adds the pack size to every pack name in the watchlist and chart title. Test added (labels unique). |
| 240 vs CPE's 245 October lines | All 245 CPE lines match a Tariff pack; 5 are Takeda-family and excluded. | Stated on the dashboard and in the findings doc. |
| "roughly four of the 20" | Back-test rate is 17 to 18%, which is 3.4 to 3.6. | "about three" in the findings doc; "three or four" where the upgraded model's 18% is quoted. |
| Training window worded two ways | Train to Dec 2022, tune on 2023-2024, refit on both, hold out Jan 2025 - Oct 2026. | Same wording everywhere. |
| Charts | - | Chance line labelled on the chart; wider margins so no axis label is clipped; the part-year bar has its own hatched style and a "5 months" label. |
| "Independent checker" | It was a second AI run (an Opus sub-agent not shown the build notes), not a person or an outside body. | Said plainly on the dashboard, in the findings doc and in the README. |

## 2. November 2026 watchlist check (CPE page read 24 Nov, 250 lines announced)
- All 240 packs shown as on concession in October rolled over. Only **5 packs have a new concession so far**; the model expected about 40 by month end. That is a clear over-forecast of new concessions this month.
- List as published on 17 Nov (first model): **1 of the top 20 and 3 of the top 50** announced so far (expected 4.2 and 8.6 by month end).
- Upgraded list (made today): **1 of the top 20 and 1 of the top 50**. On this month the upgrade did worse: two of the five new concessions were packs whose Tariff price had just been raised above the old concession price, which the new input marks down, and they came back anyway.
- The five: Amoxicillin 125mg/5ml oral suspension sugar free (100 ml); Dabigatran etexilate 110mg capsules (60); Dabigatran etexilate 110mg capsules (10); Budesonide 500micrograms/2ml nebuliser liquid unit dose vials (20); Cefalexin 250mg tablets (28).
- 41 of the 50 originally listed packs had come off concession in October, and for 28 of them the Tariff price had been raised to or above the last concession price. That matches the 18 Nov review's suspicion.
- Part-month and five cases: it proves little either way, but it is a poor month and is shown as one. The earlier build parsed 8 cookie-table rows as concession lines; fixed (lines must carry a £ price).

## 3. Which warning signs add value (validation 2023-2024 only)
Each group was added on its own to the first model, fitted on months to Dec 2022 and compared on 2023-2024. Rule set before looking: keep a point-in-time group if it raises the new-concession score (AUC-PR among packs not on concession) and the gain is positive in at least 90% of 500 resamples of the 24 validation months.

| Model | AUC-PR, all | AUC-PR, new only | Top 20 right, new only | Top 50 right, new only |
| --- | --- | --- | --- | --- |
| First model (42 inputs) | 0.864 | 0.121 | 21.2% | 12.6% |
| base without month-of-year | 0.863 | 0.120 | 20.0% | 12.3% |
| + gap | 0.869 | 0.131 | 22.5% | 13.2% |
| + season | 0.864 | 0.120 | 19.4% | 12.6% |
| + ssp | 0.864 | 0.119 | 20.6% | 12.7% |
| + suppliers_snapshot | 0.864 | 0.126 | 21.2% | 13.0% |
| + intl_shortage_lists_snapshot | 0.864 | 0.121 | 21.2% | 12.6% |
| upgraded = + gap | 0.869 | 0.131 | 22.5% | 13.2% |
| everything incl. snapshots (not eligible) | 0.870 | 0.130 | 21.5% | 13.5% |

| Sign | Gain in new-only AUC-PR | Positive in resamples | Point-in-time? | Decision |
| --- | --- | --- | --- | --- |
| Tariff price for next month vs last concession price | +0.0096 | 97% | yes | **kept** |
| Month of year + Category M reset cycle | -0.0017 | 28% | yes | dropped |
| Serious Shortage Protocol for the molecule | -0.0021 | 2% | yes | dropped |
| Medicine Supply Notifications / recalls relayed by CPE | not testable | - | yes, but only from Oct 2024 | dropped |
| Suppliers per product (dm+d, mid-2026 snapshot) | +0.0046 | 99% | **no** | not eligible |
| US FDA / EMA shortage lists (snapshots) | +0.0000 | - | **no** | no value |

Plain rates behind them (packs not on concession, Oct 2019 - Sep 2026):
- Just off concession: back on next month 19.8% if the new Tariff price is still below the last concession price, 4.16% if it was raised to cover it.
- Category M: 4.43% in quarterly reset months, 2.83% otherwise. Month of year, already in the first model, was worth +0.0011: seasonality hardly matters once the price change is known.
- SSP live for the molecule: 1.9% vs 0.66%, but only 16 Tariff molecules have had one.
- Supply notification in the last 3 months (Oct 2024 on): 1.51% vs 1.0%.
- Suppliers (Categories A and M, 2026 snapshot): none or one 0.28%, two or three 0.51%, four to seven 1.18%, eight or more 2.4%. More suppliers, more concessions: concessions cluster in crowded, cheap markets.
- On the US FDA list: 0.26% vs 0.69% (the US list is mostly hospital injections; the model never used it). EMA catalogue: 86 entries, mostly brands, none in the training years.

## 4. Holdout (Jan 2025 - Oct 2026, 77,305 pack-months), upgraded model scored once at commit `944854a`
| Model | AUC-PR, all | AUC-PR, new only | Top 20 right, new only | Top 50 right, new only | New concessions in top 50 the month before |
| --- | --- | --- | --- | --- | --- |
| First model as published (17 Nov) | 0.823 | 0.098 | 17.3% (76/440) | 11.8% | 16.8% |
| First model's inputs, refitted on the same rows | 0.822 | 0.097 | 16.4% (72/440) | 12.3% | 17.5% |
| **Upgraded model** | 0.826 | 0.101 | 17.9% (79/440) | 13.2% | 18.8% |

- The gain is real but small. Paired resampling of the 22 held-out months: positive in 89% of resamples, 5th to 95th percentile -0.0012 to +0.0084.
- By year, top 20 right (new only): 2025 17% (refit base 15%), 2026 19% (18%).
- Honesty note: these 22 months were already scored once by the first model. The upgraded model's inputs and settings were fixed on validation data and committed before it was scored, and it was scored once, but the idea for the new input came from a review that had seen the November list, so this is a second look at the same holdout period, not a fresh one. The clean test is the months from December 2026 on.

## 5. Do concessions flag shortages? Partly.
- **Aggregate (DHSC official statistics, 69 months to June 2026):** monthly packs on concession and supply issues reported to DHSC correlate at 0.41 (rank correlation 0.46). In 2026 they diverge: concessions per month about doubled on 2025 (99 to 199) while reported supply issues were flat (118 to 114).
- **Medicine Supply Notifications relayed by CPE (100 notices, Oct 2024 - Nov 2026):** 9.5% of 608 new concessions had a notice for the same molecule within three months either side, against 5.5% for packs not on concession. After a notice, 42.7% of molecules had a pack on concession within three months, against 13.1% in general.
- **Serious Shortage Protocols (85 since Oct 2019, 52 on Tariff molecules):** 59.3% on concession within three months of a protocol starting, against 9.5%.
- Reading: a formal supply notice roughly triples the odds of a concession, so concessions do carry shortage information. But about nine in ten new concessions come with no public notice for that medicine, and the 2026 surge is not matched by reported supply issues. A concession is best read as a pricing event that sometimes coincides with a shortage.
- Limits: the CPE feed is a subset of DHSC's notices and starts in October 2024; matching is by molecule name, not pack; SSPs are rare; the DHSC series has no product names. The full DHSC/SPS list needs an NHS login and was not used.

## 6. Sources added or re-checked on 24 Nov
See SOURCES.md. CPE now answers plain curl (project User-Agent) with 200 and the Python client with 403; see DECISIONS.md for how that was handled.

## Open issues
- Prescribing volume still ends at August 2026; cost figures were not refreshed.
- Supplier counts need a dated source (old dm+d releases need a TRUD account) before they can be tested fairly.
- The November check should be re-run once November's final list is in the CPE archive (early December).
