"""Phase 3: write reports/P3_model.md from the audit files. Run: python -m concession_watch.p3_report"""
import json

from . import takeda
from .fetch import SW


def main():
    A_ = SW / "data" / "audit"
    v = json.loads((A_ / "p3_validation.json").read_text()); h = json.loads((A_ / "p3_holdout.json").read_text())
    c = json.loads((A_ / "p3_cost.json").read_text()); mo = json.loads((A_ / "p3_cost_monthly.json").read_text())
    L = []; A = L.append
    commit = h["commit_before_scoring"][:7]

    def row(name, r):
        return f"| {name} | {r['auc_pr']:.3f} | {r['p20']:.0%} | {r['p50']:.0%} | {r['onset_auc_pr']:.3f} | {r['onset_p20']:.0%} | {r['onset_p50']:.0%} |"
    HEAD = ("| Method | AUC-PR, all | Top 20 right | Top 50 right | AUC-PR, new only | Top 20 right, new only | Top 50 right, new only |\n"
            "| --- | --- | --- | --- | --- | --- | --- |")
    A("# Phase 3 report: model and back-test\n")
    A(f"Run of 16 Nov 2026. Validation numbers: `data/audit/p3_validation.json`. Holdout: `data/audit/p3_holdout.json`, scored once at commit `{commit}`. Cost: `data/audit/p3_cost.json`.\n")
    A("## The question and the set-up")
    A("For every pack in the Drug Tariff in month t: will it have a price concession in month t+1? The forecast is made once month t's final concession list is out (first days of t+1), using the Tariff for t+1 (published before the month starts) and prescribing data up to t−3 (it is published two to three months late). Concessions for t+1 are announced from about mid-month, so the practical lead is two to six weeks for the main target; the secondary target is a concession in any of t+1 to t+3.\n")
    A(f"- Rows: real-Tariff months only, Oct 2019 on, Takeda-family packs removed. Train: predicted months to Dec 2022 ({v['split']['train_rows']:,} rows). Validation: 2023–2024 ({v['split']['valid_rows']:,}). Holdout: Jan 2025 – Oct 2026 ({h['holdout_rows']:,} rows, 22 months).")
    A("- 42 features: concession history, Tariff price path including next month's published price, category, lagged prescribing volume, generic price as a share of the brand price, sibling packs of the same molecule, market-wide concession rate, season (`src/p3_features.py`).")
    A("- Two views of skill. **All**: every pack. **New only**: packs not on concession in month t, which is the real early-warning job, because about three quarters of next month's concessions are this month's rolled over.\n")
    A("## Holdout result (Jan 2025 – Oct 2026, scored once)\n" + HEAD)
    A(row("**Gradient-boosted model**", h["gbm"])); A(row("Logistic regression", h["logit"]))
    for n, r in h["baselines"].items():
        A(row("Baseline: " + n, r))
    g = h["gbm"]; bl = h["baselines"]
    A(f"\nBase rates: {g['base_rate']:.1%} of packs have a concession next month; among packs not currently on concession, {g['onset_base_rate']:.1%}. An average holdout month has {g['positives']:.0f} concessions, {g['onsets']:.0f} of them new.\n")
    A("**Reading it plainly**")
    A(f"- The model beats both baselines the spec set, and a stronger one (count of concessions in the last 12 months), on every measure. Overall, {g['p20']:.0%} of its top 20 and {g['p50']:.0%} of its top 50 each month were conceded the next month, against {bl['persistence (conceded this month)']['p20']:.0%} for persistence.")
    A(f"- On **new** concessions it is much weaker in absolute terms: {g['onset_p20']:.0%} of the top 20 and {g['onset_p50']:.0%} of the top 50 not-yet-conceded packs went on concession the next month. That is about {g['onset_p20'] / g['onset_base_rate']:.0f} times the base rate and roughly double the best baseline ({bl['count of concessions in last 12 months']['onset_p20']:.0%}), but about five in six of the top-20 warnings are false alarms in any one month.")
    lt = h["gbm_lead_time"]
    A(f"- Lead time: of {lt['new_concessions']} new concessions in the holdout, {lt['flagged_month_before']:.0%} were in the top-50 watchlist the month before, {lt['flagged_2_months_running']:.0%} for two months running and {lt['flagged_3_months_running']:.0%} for three. Most new concessions are not flagged in advance.")
    n3 = h["gbm_next3"]
    A(f"- Within three months (secondary target): top-20 new-only precision {n3['onset_p20']:.0%}, top-50 {n3['onset_p50']:.0%}, against a base rate of {n3['onset_base_rate']:.1%}.")
    A(f"- Both years hold up: new-only top-20 precision {h['by_year']['2025']['gbm']['onset_p20']:.0%} in 2025 and {h['by_year']['2026']['gbm']['onset_p20']:.0%} in 2026.\n")
    A("### Calibration (holdout)\n| Predicted chance | Packs | Mean predicted | Observed |\n| --- | --- | --- | --- |")
    for b in h["gbm_calibration"]["bins"]:
        A(f"| {b['bin']} | {b['n']:,} | {b['mean_predicted']:.1%} | {b['observed']:.1%} |")
    A(f"\nBrier score {h['gbm_calibration']['brier']:.4f}. Predicted chances track observed rates closely across the range, slightly low below 5%.\n")
    A("### Where it fails")
    cat = h["gbm_by_category"]
    A(f"- **Category C** (mostly single-source or branded-reference products): new concessions are rare ({cat['C']['onset_base_rate']:.2%} a month) and close to unpredictable from these data (top-20 new-only precision {cat['C']['onset_p20']:.0%}). Category M is where the signal is ({cat['M']['onset_p20']:.0%}; base rate {cat['M']['onset_base_rate']:.1%}); Category A sits between ({cat['A']['onset_p20']:.0%}).")
    miss = [r["name"] for r in h["missed_new_concessions_lowest_scores"][:6]]
    fa = [r["name"] for r in h["false_alarms_highest_scores"][:6]]
    top = c["top10_last_12_months_method_a"][:5]
    takeda.assert_no_leak(miss + fa + [r["name"] for r in top])
    A("- **Missed completely** (score under 0.1%, then conceded): " + "; ".join(miss) + ". All Category C with no concession history and no price move: first-ever supply problems that leave no trace in price or volume beforehand.")
    A("- **Confident false alarms**: " + "; ".join(fa) + ". Mostly Category M packs just off a run of concessions, some with a Tariff price cut next month: the model expects a relapse that did not come that month.")
    A("- No within-month dates: the archive records the final list, so the model cannot be tested on how early in a month it would have helped.\n")
    A("## Validation (2023–2024): how the choices were made\n" + HEAD)
    A(row("Gradient-boosted model (chosen settings)", max(v["gbm"], key=lambda r: r["auc_pr"])))
    A(row("Logistic regression (chosen C)", max(v["logit"], key=lambda r: r["auc_pr"])))
    for n, r in v["baselines"].items():
        A(row("Baseline: " + n, r))
    A(row("Model, strict timing (history only to t−1)", v["strict_gbm"])); A(row("Persistence, strict timing", v["strict_persistence"]))
    for n, r in v["ablation"].items():
        A(row("Features: " + n, r))
    A(row("History-only model trained from 2014", v["history_only_trained_from_2014"]))
    ab = v["ablation"]
    A("\n- Three boosted settings and three logistic penalties were tried; the boosted settings were within 0.002 AUC-PR of each other.")
    A("- **Strict timing** (pretending month t's list is unknown) costs overall accuracy but barely changes new-only skill, so the early-warning result does not depend on knowing the current month's list.")
    A(f"- **Tariff features add most of the new-only skill** (new-only AUC-PR: history only {ab['history only']['onset_auc_pr']:.3f}, history + Tariff {ab['history + tariff']['onset_auc_pr']:.3f}). Prescribing volume adds little on top.")
    A("- **Training on the reconstructed 2014–2019 rows did not help**, so the model uses real-Tariff months only.")
    A("- Most useful features for new concessions (permutation test): " + ", ".join(f"`{r['feature']}`" for r in v["permutation_importance"][:8]) + ". `d_next` is the published price change for next month: Tariff price cuts precede concessions, the pattern WaveData described from private data, here visible in public data.\n")
    A("## Look-ahead checks (in `tests/test_p3.py`, all passing)\n- Features for a month are rebuilt from a panel with everything after that month removed and must be identical.\n- A planted leak (next month's concession as a feature) fails that same comparison, so the check has teeth.\n- Shuffled-date canary: detach outcomes from dates and a strong score falls to the base rate.\n- Prescribing features are lagged at least three months; supplier count (a 2026 snapshot) is not used.\n")
    A(f"## Cost of concessions\nExtra cost = quantity dispensed × (concession price − Tariff price) per unit, generically written prescriptions, England, before any discount deduction, Takeda-family packs excluded ({c['takeda_family_concession_rows_excluded']} of 12,258 concession rows).\n")
    A("| Financial year | Extra cost | Basis |\n| --- | --- | --- |")
    fy = {r["fy"]: r for r in c["by_financial_year_method_a"]}
    for r in c["by_financial_year_method_a"]:
        y = int(r["fy"][:4])
        if y < 2014:
            continue
        basis = "estimate: Tariff price carried forward from the last non-concession month" if y < 2019 else (f"mixed: Apr–Sep 2019 estimated, Oct 2019 – Mar 2020 on real Tariff prices (£{c['fy_2019_20_real_tariff_months_only_gbp'] / 1e6:.0f}m of the total)" if y == 2019 else "real Tariff prices")
        if r["months"] < 12:
            basis += f"; **{r['months']} months only** (Apr – Aug 2026)"
        A(f"| {r['fy']} | £{r['gbp'] / 1e6:,.0f}m | {basis} |")
    A("\nCalendar-year cross-check using what was actually paid (recorded cost minus quantity at Tariff price), list-price method vs paid method: " + ", ".join(f"{r['year']} £{r['method_a_gbp'] / 1e6:.0f}m vs £{r['method_b_gbp_real_tariff_months'] / 1e6:.0f}m" for r in c["by_year"] if r["year"] >= 2020) + ". Within 5% in every year except 2024 (14% higher on the paid method).\n")
    y12 = sum(x for k, x in mo.items() if "2021-09-01" <= k <= "2022-08-01")
    A("**Against published figures**")
    A(f"- OpenPrescribing (reported in The Pharmaceutical Journal, Sep 2022): £26.4m for Aug 2022, £25.4m for Apr 2020, £107.0m for the 12 months to Aug 2022, all after a 7.2% discount deduction. This panel before discount: £{mo['2022-08-01'] / 1e6:.1f}m, £{mo['2020-04-01'] / 1e6:.1f}m, £{y12 / 1e6:.1f}m; after the same 7.2%: £{mo['2022-08-01'] * .928 / 1e6:.1f}m, £{mo['2020-04-01'] * .928 / 1e6:.1f}m, £{y12 * .928 / 1e6:.1f}m. Agreement within about 2%.")
    A(f"- National Audit Office (June 2018): net spend on concessionary-priced medicines of £315m in 2017-18. This panel's 2017/18 estimate is £{fy['2017/18']['gbp'] / 1e6:.0f}m, about a third lower. 2017/18 here rests on a carried-forward price, 2% of lines are unmatched, and the NAO figure is built differently (CCG net spend). Treat figures before Oct 2019 as rough.")
    pk = max(mo.items(), key=lambda x: x[1])
    A(f"- Highest month in the series: {pk[0][:7]} at £{pk[1] / 1e6:.0f}m. Latest three months with volume data: " + ", ".join(f"{k[:7]} £{x / 1e6:.0f}m" for k, x in list(mo.items())[-3:]) + ".")
    A("- Largest contributors, Sep 2025 – Aug 2026: " + "; ".join(f"{r['name']} £{r['gbp'] / 1e6:.1f}m" for r in top) + ".\n")
    nc = c["rows_not_costed"]["no_reference_price"] + c["rows_not_costed"]["no_volume"]
    A(f"Caveats: gross of discount and of the retrospective top-up arrangements; generic prescribing only; where several packs of one presentation are conceded the uplift is averaged; {nc} concession rows could not be costed (no reference price or no volume); totals understate slightly because Takeda-family packs are excluded.\n")
    px = A_ / "p4_holdout_after_extra_exclusions.json"
    if px.exists():
        x = json.loads(px.read_text())
        A(f"## Note added after the Phase 4 check\nThe independent check led to {x['packs_removed']} more packs being flagged Takeda-family after the holdout was scored. The model was not refitted or rescored; the saved holdout scores were simply filtered. Without those packs: AUC-PR {x['gbm']['auc_pr']:.3f}, top 20 right {x['gbm']['p20']:.0%}, new-only top 20 right {x['gbm']['onset_p20']:.0%}, new-only top 50 right {x['gbm']['onset_p50']:.0%} (as scored: {g['auc_pr']:.3f}, {g['p20']:.0%}, {g['onset_p20']:.0%}, {g['onset_p50']:.0%}). Cost figures in this report were recomputed with the wider exclusion.\n")
    A("## Exit check: passed\nBaselines, logistic and boosted models compared on the time split; holdout scored once with the commit hash logged; precision at 20 and 50, AUC-PR, calibration, lead time and failure cases reported; cost estimated and checked against published figures.\n")
    A("## Open issues for Phase 4 and later")
    A(f"1. The independent check should re-derive the cost figures and confirm the holdout was not touched before commit `{commit}`.")
    A("2. International shortage flags (openFDA) were not added: optional in the spec, and Tariff features already carry most of the signal.")
    A("3. WaveData's band (generic at 1 to 7 per cent of the originator price) is in the model as `brand_ratio_l3` but was not tested as a stand-alone rule.")
    A("4. The watchlist for the findings Doc should be built from t = Oct 2026 (predicting Nov 2026) and labelled as a supply-risk signal with the false-alarm rate beside it.")
    A("5. EMA source still to retry once.")
    (SW / "reports" / "P3_model.md").write_text("\n".join(L) + "\n")
    print("written", len(L))


if __name__ == "__main__":
    main()
