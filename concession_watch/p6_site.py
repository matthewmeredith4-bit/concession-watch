"""Phase 6: build the static Concession Watch dashboard (site/index.html).

Reads only committed audit files and the panel; every product table passes through
takeda.publishable() and the finished page is scanned for flagged names before it is written.

    uv run python -m concession_watch.p6_site
"""
from __future__ import annotations

import json
from datetime import date

import polars as pl
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import takeda
from .fetch import SW

AUDIT = SW / "data" / "audit"
SITE = SW / "site"
FIRST = date(2019, 10, 1)


def j(name):
    return json.loads((AUDIT / name).read_text())


def backtest_monthly() -> list[dict]:
    """Per held-out month: of the 20 highest-scored packs not yet on concession, how many were conceded next month.
    hits20 = upgraded model, hits20_v1 = the model as first published; both on the same 77,305 published rows."""
    s = pl.read_parquet(SW / "data" / "stage" / "holdout_scores_v2.parquet").filter(pl.col("conc_t") == 0)
    v1 = pl.read_parquet(SW / "data" / "stage" / "holdout_scores_published.parquet").filter(pl.col("conc_t") == 0)
    old = {m: int(g.sort("score", descending=True).head(20)["y_next1"].sum()) for (m,), g in v1.group_by("month")}
    out = []
    for (m,), g in s.group_by("month", maintain_order=True):
        top = g.sort("score", descending=True).head(20)
        t = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
        out.append({"target": t.strftime("%b %y"), "hits20": int(top["y_next1"].sum()), "hits20_v1": old.get(m),
                    "new": int(g["y_next1"].sum()), "chance20": round(20 * g["y_next1"].mean(), 2), "k": t.strftime("%Y-%m")})
    return sorted(out, key=lambda r: r["k"])


def signal_rows(v, h8, f5, f8) -> list[dict]:
    """The "which warning signs matter" table: every number comes from an audit file."""
    g = v["gains_vs_base"]
    r = lambda rows, key: next(x["rate_pct"] for x in rows if x[next(k for k in x if k not in ("pack_months", "new_concessions", "rate_pct"))].startswith(key))
    t, l = f5["by_next_month_tariff_change"], f5["by_months_since_last_concession"]
    off, sup = f8["just_off_concession_by_new_tariff_price"], f8["suppliers_snapshot_2026"]
    fmt = lambda x: ("+" if x >= 0 else "\u2212") + f"{abs(x):.3f}"
    return [
        {"sign": "Tariff price cut published for next month", "source": "NHSBSA Drug Tariff", "verdict": "Matters",
         "plain": f"{r(t, '1'):.1f}% of packs with a cut of 20% or more got a new concession the next month, against {r(t, '3'):.1f}% when the price was flat.",
         "test": "In the model since the first version"},
        {"sign": "Came off concession recently", "source": "CPE concession lists", "verdict": "Matters",
         "plain": f"{r(l, '1'):.1f}% of packs that came off concession last month went straight back on, against {r(l, '5'):.1f}% for packs never conceded.",
         "test": "In the model since the first version"},
        {"sign": "New Tariff price still below the last concession price", "source": "NHSBSA Drug Tariff + CPE", "verdict": "Matters (new)",
         "plain": f"Among packs just off concession, {r(off, '1'):.1f}% went back on when the Tariff price stayed below the old concession price, against {r(off, '2'):.1f}% when it had been raised to cover it.",
         "test": f"Validation: {fmt(g['gap']['gain_onset_auc_pr'])} on the new-concession score (positive in {round(g['gap']['bootstrap']['share_positive'] * 100)}% of resamples). Added to the model"},
        {"sign": "Season and the quarterly Category M reset", "source": "calendar", "verdict": "No extra value",
         "plain": f"Category M packs get more new concessions in reset months ({r(f8['category_m_by_reset_cycle'], '1'):.1f}% against {r(f8['category_m_by_reset_cycle'], '2'):.1f}%), but the model already sees the price change itself.",
         "test": f"Validation: {fmt(g['season']['gain_onset_auc_pr'])}. Left out"},
        {"sign": "Serious Shortage Protocol for the same molecule", "source": "NHSBSA SSP list", "verdict": "Real but too rare",
         "plain": f"{r(f8['ssp_live_for_molecule'], 'yes'):.1f}% against {r(f8['ssp_live_for_molecule'], 'no'):.1f}% without one, but only 16 Drug Tariff molecules have ever had one.",
         "test": f"Validation: {fmt(g['ssp']['gain_onset_auc_pr'])}. Left out"},
        {"sign": "Medicine Supply Notification in the last 3 months", "source": "DHSC notices as relayed in CPE news", "verdict": "Weak, and cannot be back-tested",
         "plain": f"{r(f8['supply_notification_last_3_months']['rows'], 'yes'):.1f}% against {r(f8['supply_notification_last_3_months']['rows'], 'no'):.1f}% without one. The public feed only reaches back to October 2024.",
         "test": "No history in the training or validation years. Left out"},
        {"sign": "Number of suppliers listed for the product", "source": "NHS dm+d (mid-2026 snapshot)", "verdict": "Promising, not yet usable",
         "plain": f"Crowded markets get more concessions, not fewer: {r(sup, '4'):.1f}% with eight or more suppliers against {r(sup, '2'):.1f}% with two or three (Categories A and M).",
         "test": f"Validation: {fmt(g['suppliers_snapshot']['gain_onset_auc_pr'])}, but today's supplier list is used for past months, which flatters it. Left out until a dated source exists"},
        {"sign": "On the US FDA or EMA shortage list", "source": "openFDA, EMA catalogue (snapshots)", "verdict": "No value",
         "plain": f"Packs whose molecule is on the US list were less likely to get a new concession ({r(f8['on_us_fda_shortage_list_snapshot'], 'yes'):.2f}% against {r(f8['on_us_fda_shortage_list_snapshot'], 'no'):.2f}%): that list is mostly hospital injections. The EMA list has 86 entries, mostly brands.",
         "test": "Validation: no change at all. Left out"},
    ]


def histories(vmpps: list) -> dict:
    p = takeda.publishable(pl.read_parquet(SW / "data" / "panel.parquet")).filter(
        pl.col("vmpp").is_in(vmpps) & (pl.col("month") >= FIRST) & (pl.col("spine_source") == "tariff_file"))
    out = {}
    for (v,), g in p.sort("month").group_by("vmpp", maintain_order=True):
        out[str(v)] = {"m": [d.strftime("%Y-%m") for d in g["month"]],
                       "t": [None if x is None else round(x / 100, 2) for x in g["tariff_price_pence"]],
                       "c": [None if (x is None or not k) else round(x / 100, 2)
                             for x, k in zip(g["concession_pence"], g["conceded"])]}
    return out


def build() -> dict:
    w, h, cost, f = j("p5_watchlist.json"), j("p3_holdout.json"), j("p3_cost.json"), j("p5_findings.json")
    hp, h8, v8, f8, px = j("p4_holdout_after_extra_exclusions.json"), j("p8_holdout.json"), j("p8_validation.json"), j("p8_findings.json"), j("p8_proxy.json")
    monthly = {k[:7]: v for k, v in j("p3_cost_monthly.json").items() if k >= "2019-10"}
    rows = w["top50_new"]
    takeda.assert_no_leak([r["name"] for r in rows])
    methods = [("Upgraded model (24 Nov 2026)", h8["upgraded"]), ("Model as first published (17 Nov 2026)", hp["gbm"]),
               ("Logistic regression", h["logit"])] + [("Rule: " + k, v) for k, v in h["baselines"].items()]
    pct = lambda x: round(100 * x)
    lab = lambda ym: date(int(ym[:4]), int(ym[5:7]), 1).strftime("%B %Y")
    fy = [{"fy": r["fy"], "m": round(r["gbp"] / 1e6, 1), "months": r["months"], "est": r["fy"] <= "2019/20",
           "part": r["months"] < 12 and r["fy"] > "2019/20"} for r in cost["by_financial_year_method_a"] if r["fy"] >= "2014/15"]
    full = [x for x in fy if not x["part"] and not x["est"]]
    peak = max(full, key=lambda x: x["m"])
    cur, prev = fy[-1], fy[-2]
    mm = px["dhsc_aggregate"]["by_year"]
    y25, y26 = next(x for x in mm if x["year"] == 2025), next(x for x in mm if x["year"] == 2026)
    msn = px["medicine_supply_notifications"]
    bt = backtest_monthly()
    return {
        "target_label": lab(w["target_month"]), "feature_label": lab(w["feature_month"]),
        "volume_label": lab(cost["volume_to"]),
        "as_of_label": date.fromisoformat(w["as_of"][:10]).strftime("%-d %B %Y"),
        "as_of": w["as_of"][:10], "feature_month": w["feature_month"][:7], "target_month": w["target_month"][:7],
        "summary": {k: w[k] for k in ("packs_scored", "on_concession_now", "not_on_concession_now",
                                      "expected_concessions_next_month", "expected_rollovers", "expected_new")},
        "lines": w["concession_lines_feature_month"],
        "part_month": w["part_month_check"], "v1_list": w["v1_list_as_published"],
        "expected_hits": {"top20": w["expected_hits_top20"], "top50": w["expected_hits_top50"]},
        "watch": [{"rank": r["rank"], "vmpp": str(r["vmpp"]), "name": r["label"], "cat": r["category"],
                   "price": None if r["tariff_next_pence"] is None else round(r["tariff_next_pence"] / 100, 2),
                   "c12": r["conc_cnt12"], "since": r["months_since_conc"], "covered": r["priced_in"],
                   "score": r["score"], "ann": r["announced_so_far"]} for r in rows],
        "hist": histories([r["vmpp"] for r in rows]),
        "methods": [{"name": n, "p20": pct(m["p20"]), "p50": pct(m["p50"]), "n20": pct(m["onset_p20"]),
                     "n50": pct(m["onset_p50"])} for n, m in methods],
        "base_new": round(100 * hp["gbm"]["onset_base_rate"], 1),
        "lead": h8["upgraded_lead_time"], "lead_v1": hp["gbm_lead_time"], "calib": h8["upgraded_calibration"]["bins"],
        "bt": bt, "hits": {"up": sum(b["hits20"] for b in bt), "v1": sum(b["hits20_v1"] for b in bt), "picks": 20 * len(bt),
                           "refit": sum(r["hits20_base"] for r in h8["monthly_new_only"])},
        "boot": h8["paired_month_bootstrap_onset_auc_pr"],
        "holdout": {"months": h["holdout_months"], "commit": h["commit_before_scoring"][:7], "commit_v2": h8["commit_before_scoring"][:7],
                    "rows": hp["rows_kept"], "rows_scored": hp["rows_scored"], "packs_removed": hp["packs_removed"]},
        "split": {"train": v8["rows"]["train"], "valid": v8["rows"]["valid"]},
        "fy": fy, "peak": peak, "cur": cur, "prev": prev,
        "run_rate": {"cur": round(cur["m"] / cur["months"], 1), "peak": round(peak["m"] / 12, 1), "prev": round(prev["m"] / 12, 1)},
        "monthly": [{"m": k, "v": round(v / 1e6, 2)} for k, v in sorted(monthly.items())],
        "top_cost": [{"name": r["name"], "m": round(r["gbp"] / 1e6, 1)} for r in cost["top10_last_12_months_method_a"]],
        "volume_to": cost["volume_to"][:7],
        "signals": {"tariff": f["by_next_month_tariff_change"], "last": f["by_months_since_last_concession"]},
        "signs": signal_rows(v8, h8, f, f8), "gap": f8["just_off_concession_by_new_tariff_price"],
        "proxy": {"msn": msn, "ssp": px["serious_shortage_protocols"], "agg": {k: v for k, v in px["dhsc_aggregate"].items() if k != "monthly"},
                  "per_month": {"n25": round(y25["supply_issue_notifications"] / y25["months"]), "n26": round(y26["supply_issue_notifications"] / y26["months"]),
                                "c25": round(y25["concessions"] / y25["months"]), "c26": round(y26["concessions"] / y26["months"])},
                  "monthly": px["dhsc_aggregate"]["monthly"]},
        "missed_pct": round(100 * (1 - h8["upgraded_lead_time"]["flagged_month_before"])),
        "nov_final": (j("p9_nov_complete_check.json") if (AUDIT / "p9_nov_complete_check.json").exists()
                      else j("p9_nov_final_check.json") if (AUDIT / "p9_nov_final_check.json").exists() else None),
    }


def main():
    data = build()
    env = Environment(loader=FileSystemLoader(SITE / "templates"), autoescape=select_autoescape(["html"]))
    html = env.get_template("index.html.j2").render(d=data, data_json=json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    leaks = takeda.leaks_in_text(html)
    if leaks:
        raise AssertionError(f"Takeda-family product in site output: {leaks[:5]}")
    tmp = SITE / "index.html.tmp"
    tmp.write_text(html)
    tmp.replace(SITE / "index.html")
    (AUDIT / "p6_site_data.json").write_text(json.dumps({k: v for k, v in data.items() if k != "hist"}, indent=1))
    print("site", (SITE / "index.html").stat().st_size, "bytes;", len(data["watch"]), "watch rows;", len(data["hist"]),
          "histories;", len(data["bt"]), "back-test months")


if __name__ == "__main__":
    main()
