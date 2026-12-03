# Phase 3 report: model and back-test

Run of 16 Nov 2026. Validation numbers: `data/audit/p3_validation.json`. Holdout: `data/audit/p3_holdout.json`, scored once at commit `ab527df`. Cost: `data/audit/p3_cost.json`.

## The question and the set-up
For every pack in the Drug Tariff in month t: will it have a price concession in month t+1? The forecast is made once month t's final concession list is out (first days of t+1), using the Tariff for t+1 (published before the month starts) and prescribing data up to t−3 (it is published two to three months late). Concessions for t+1 are announced from about mid-month, so the practical lead is two to six weeks for the main target; the secondary target is a concession in any of t+1 to t+3.

- Rows: real-Tariff months only, Oct 2019 on, Takeda-family packs removed. Train: predicted months to Dec 2022 (144,108 rows). Validation: 2023–2024 (89,588). Holdout: Jan 2025 – Oct 2026 (77,908 rows, 22 months).
- 42 features: concession history, Tariff price path including next month's published price, category, lagged prescribing volume, generic price as a share of the brand price, sibling packs of the same molecule, market-wide concession rate, season (`src/p3_features.py`).
- Two views of skill. **All**: every pack. **New only**: packs not on concession in month t, which is the real early-warning job, because about three quarters of next month's concessions are this month's rolled over.

## Holdout result (Jan 2025 – Oct 2026, scored once)
| Method | AUC-PR, all | Top 20 right | Top 50 right | AUC-PR, new only | Top 20 right, new only | Top 50 right, new only |
| --- | --- | --- | --- | --- | --- | --- |
| **Gradient-boosted model** | 0.823 | 99% | 96% | 0.098 | 17% | 12% |
| Logistic regression | 0.794 | 95% | 90% | 0.091 | 17% | 12% |
| Baseline: persistence (conceded this month) | 0.620 | 78% | 78% | 0.010 | 1% | 1% |
| Baseline: any concession in last 12 months | 0.305 | 35% | 35% | 0.023 | 5% | 5% |
| Baseline: count of concessions in last 12 months | 0.648 | 80% | 78% | 0.025 | 8% | 6% |

Base rates: 4.3% of packs have a concession next month; among packs not currently on concession, 1.0%. An average holdout month has 152 concessions, 35 of them new.

**Reading it plainly**
- The model beats both baselines the spec set, and a stronger one (count of concessions in the last 12 months), on every measure. Overall, 99% of its top 20 and 96% of its top 50 each month were conceded the next month, against 78% for persistence.
- On **new** concessions it is much weaker in absolute terms: 17% of the top 20 and 12% of the top 50 not-yet-conceded packs went on concession the next month. That is about 17 times the base rate and roughly double the best baseline (8%), but about five in six of the top-20 warnings are false alarms in any one month.
- Lead time: of 772 new concessions in the holdout, 17% were in the top-50 watchlist the month before, 3% for two months running and 1% for three. Most new concessions are not flagged in advance.
- Within three months (secondary target): top-20 new-only precision 25%, top-50 20%, against a base rate of 2.7%.
- Both years hold up: new-only top-20 precision 16% in 2025 and 18% in 2026.

### Calibration (holdout)
| Predicted chance | Packs | Mean predicted | Observed |
| --- | --- | --- | --- |
| 0.00-0.01 | 58,918 | 0.1% | 0.2% |
| 0.01-0.02 | 5,727 | 1.5% | 2.5% |
| 0.02-0.05 | 6,723 | 3.1% | 3.6% |
| 0.05-0.10 | 2,279 | 6.8% | 6.9% |
| 0.10-0.20 | 977 | 13.7% | 10.4% |
| 0.20-0.40 | 332 | 27.4% | 25.3% |
| 0.40-0.60 | 278 | 50.7% | 48.6% |
| 0.60-0.80 | 741 | 72.4% | 76.0% |
| 0.80-1.00 | 1,933 | 92.1% | 93.7% |

Brier score 0.0140. Predicted chances track observed rates closely across the range, slightly low below 5%.

### Where it fails
- **Category C** (mostly single-source or branded-reference products): new concessions are rare (0.16% a month) and close to unpredictable from these data (top-20 new-only precision 5%). Category M is where the signal is (16%; base rate 4.8%); Category A sits between (8%).
- **Missed completely** (score under 0.1%, then conceded): Phenelzine 15mg tablets; Lidocaine 2% cream; Conjugated oestrogens 300microgram / Medroxyprogesterone 1.5mg modified-release tablets; Ivermectin 10mg/g cream; Flucloxacillin 1g powder for solution for injection vials; Flucloxacillin 500mg powder for solution for injection vials. All Category C with no concession history and no price move: first-ever supply problems that leave no trace in price or volume beforehand.
- **Confident false alarms**: Olanzapine 7.5mg tablets; Ondansetron 4mg tablets; Esomeprazole 20mg gastro-resistant capsules; Propranolol 80mg modified-release capsules; Levothyroxine sodium 12.5microgram tablets; Propantheline bromide 15mg tablets. Mostly Category M packs just off a run of concessions, some with a Tariff price cut next month: the model expects a relapse that did not come that month.
- No within-month dates: the archive records the final list, so the model cannot be tested on how early in a month it would have helped.

## Validation (2023–2024): how the choices were made
| Method | AUC-PR, all | Top 20 right | Top 50 right | AUC-PR, new only | Top 20 right, new only | Top 50 right, new only |
| --- | --- | --- | --- | --- | --- | --- |
| Gradient-boosted model (chosen settings) | 0.865 | 100% | 97% | 0.123 | 20% | 13% |
| Logistic regression (chosen C) | 0.824 | 95% | 93% | 0.086 | 16% | 12% |
| Baseline: persistence (conceded this month) | 0.677 | 81% | 81% | 0.007 | 1% | 1% |
| Baseline: any concession in last 12 months | 0.345 | 38% | 38% | 0.029 | 6% | 6% |
| Baseline: count of concessions in last 12 months | 0.717 | 83% | 82% | 0.032 | 7% | 6% |
| Model, strict timing (history only to t−1) | 0.757 | 99% | 93% | 0.107 | 17% | 13% |
| Persistence, strict timing | 0.396 | 60% | 60% | 0.019 | 10% | 7% |
| Features: history only | 0.832 | 98% | 94% | 0.068 | 14% | 10% |
| Features: history + tariff | 0.864 | 99% | 97% | 0.116 | 19% | 12% |
| Features: tariff + volume (no concession history) | 0.537 | 85% | 74% | 0.054 | 9% | 7% |
| History-only model trained from 2014 | 0.832 | 98% | 94% | 0.072 | 16% | 12% |

- Three boosted settings and three logistic penalties were tried; the boosted settings were within 0.002 AUC-PR of each other.
- **Strict timing** (pretending month t's list is unknown) costs overall accuracy but barely changes new-only skill, so the early-warning result does not depend on knowing the current month's list.
- **Tariff features add most of the new-only skill** (new-only AUC-PR: history only 0.068, history + Tariff 0.116). Prescribing volume adds little on top.
- **Training on the reconstructed 2014–2019 rows did not help**, so the model uses real-Tariff months only.
- Most useful features for new concessions (permutation test): `months_since_conc`, `conc_t`, `d_next`, `cat_conc_share_t`, `generic_share_l3`, `log_nic_l3`, `log_items_l3`, `sib_conc_t`. `d_next` is the published price change for next month: Tariff price cuts precede concessions, the pattern WaveData described from private data, here visible in public data.

## Look-ahead checks (in `tests/test_p3.py`, all passing)
- Features for a month are rebuilt from a panel with everything after that month removed and must be identical.
- A planted leak (next month's concession as a feature) fails that same comparison, so the check has teeth.
- Shuffled-date canary: detach outcomes from dates and a strong score falls to the base rate.
- Prescribing features are lagged at least three months; supplier count (a 2026 snapshot) is not used.

## Cost of concessions
Extra cost = quantity dispensed × (concession price − Tariff price) per unit, generically written prescriptions, England, before any discount deduction, Takeda-family packs excluded (321 of 12,258 concession rows).

| Financial year | Extra cost | Basis |
| --- | --- | --- |
| 2014/15 | £29m | estimate: Tariff price carried forward from the last non-concession month |
| 2015/16 | £55m | estimate: Tariff price carried forward from the last non-concession month |
| 2016/17 | £49m | estimate: Tariff price carried forward from the last non-concession month |
| 2017/18 | £211m | estimate: Tariff price carried forward from the last non-concession month |
| 2018/19 | £179m | estimate: Tariff price carried forward from the last non-concession month |
| 2019/20 | £103m | mixed: Apr–Sep 2019 estimated, Oct 2019 – Mar 2020 on real Tariff prices (£55m of the total) |
| 2020/21 | £145m | real Tariff prices |
| 2021/22 | £55m | real Tariff prices |
| 2022/23 | £334m | real Tariff prices |
| 2023/24 | £216m | real Tariff prices |
| 2024/25 | £154m | real Tariff prices |
| 2025/26 | £156m | real Tariff prices |
| 2026/27 | £159m | real Tariff prices; **5 months only** (Apr – Aug 2026) |

Calendar-year cross-check using what was actually paid (recorded cost minus quantity at Tariff price), list-price method vs paid method: 2020 £164m vs £171m, 2021 £49m vs £50m, 2022 £262m vs £265m, 2023 £263m vs £271m, 2024 £182m vs £207m, 2025 £116m vs £122m, 2026 £218m vs £222m. Within 5% in every year except 2024 (14% higher on the paid method).

**Against published figures**
- OpenPrescribing (reported in The Pharmaceutical Journal, Sep 2022): £26.4m for Aug 2022, £25.4m for Apr 2020, £107.0m for the 12 months to Aug 2022, all after a 7.2% discount deduction. This panel before discount: £28.7m, £27.4m, £117.5m; after the same 7.2%: £26.6m, £25.4m, £109.0m. Agreement within about 2%.
- National Audit Office (June 2018): net spend on concessionary-priced medicines of £315m in 2017-18. This panel's 2017/18 estimate is £211m, about a third lower. 2017/18 here rests on a carried-forward price, 2% of lines are unmatched, and the NAO figure is built differently (CCG net spend). Treat figures before Oct 2019 as rough.
- Highest month in the series: 2022-12 at £54m. Latest three months with volume data: 2026-06 £39m, 2026-07 £33m, 2026-08 £30m.
- Largest contributors, Sep 2025 – Aug 2026: Aspirin 75mg dispersible tablets £17.9m; Bisoprolol 1.25mg tablets £11.4m; Sumatriptan 50mg tablets £9.9m; Ramipril 1.25mg capsules £9.8m; Indapamide 2.5mg tablets £9.5m.

Caveats: gross of discount and of the retrospective top-up arrangements; generic prescribing only; where several packs of one presentation are conceded the uplift is averaged; 180 concession rows could not be costed (no reference price or no volume); totals understate slightly because Takeda-family packs are excluded.

## Note added after the Phase 4 check
The independent check led to 29 more packs being flagged Takeda-family after the holdout was scored. The model was not refitted or rescored; the saved holdout scores were simply filtered. Without those packs: AUC-PR 0.823, top 20 right 99%, new-only top 20 right 17%, new-only top 50 right 12% (as scored: 0.823, 99%, 17%, 12%). Cost figures in this report were recomputed with the wider exclusion.

## Exit check: passed
Baselines, logistic and boosted models compared on the time split; holdout scored once with the commit hash logged; precision at 20 and 50, AUC-PR, calibration, lead time and failure cases reported; cost estimated and checked against published figures.

## Open issues for Phase 4 and later
1. The independent check should re-derive the cost figures and confirm the holdout was not touched before commit `ab527df`.
2. International shortage flags (openFDA) were not added: optional in the spec, and Tariff features already carry most of the signal.
3. WaveData's band (generic at 1 to 7 per cent of the originator price) is in the model as `brand_ratio_l3` but was not tested as a stand-alone rule.
4. The watchlist for the findings Doc should be built from t = Oct 2026 (predicting Nov 2026) and labelled as a supply-risk signal with the false-alarm rate beside it.
5. EMA source still to retry once.
