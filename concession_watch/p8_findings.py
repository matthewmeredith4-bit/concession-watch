"""Upgrade run (24 Nov 2026): plain rates behind the "which warning signs matter" story.

Rates of NEW concessions next month among packs not on concession, real-Tariff months, Takeda-family
packs excluded. Descriptive only: the back-test numbers come from p8_model.py.

    uv run python -m concession_watch.p8_findings
"""
from __future__ import annotations

import json

import polars as pl

from . import p3_features as F
from . import p8_features as F8
from . import takeda
from .fetch import SW

AUDIT = SW / "data" / "audit"


def table(df: pl.DataFrame, expr: pl.Expr, name: str) -> list[dict]:
    return (df.with_columns(expr.alias(name)).group_by(name)
            .agg(pl.len().alias("pack_months"), pl.col("y_next1").sum().alias("new_concessions"),
                 (pl.col("y_next1").mean() * 100).round(2).alias("rate_pct")).sort(name).to_dicts())


def main():
    f = pl.read_parquet(F8.OUT).filter((pl.col("spine_source") == "tariff_file") & (pl.col("month") >= F.FIRST_REAL_TARIFF)
                                       & pl.col("y_next1").is_not_null())
    f = takeda.publishable(f).with_columns(pl.col("y_next1").cast(pl.Int8))
    new = f.filter(pl.col("conc_t") == 0)
    res = {"rows_not_on_concession": new.height, "months": [str(f["month"].min()), str(f["month"].max())],
           "base_rate_new_pct": round(new["y_next1"].mean() * 100, 2)}
    off = new.filter(pl.col("months_since_conc") == 1)
    res["just_off_concession_by_new_tariff_price"] = table(off.filter(pl.col("priced_in").is_not_null()), (
        pl.when(pl.col("priced_in") == 1).then(pl.lit("2 Tariff price raised to or above the last concession price"))
        .otherwise(pl.lit("1 Tariff price still below the last concession price"))), "group")
    g = pl.col("gap_next_lastconc")
    res["off_concession_within_12_months_by_gap"] = table(new.filter(g.is_not_null() & (pl.col("months_since_conc") <= 12)), (
        pl.when(g < -0.25).then(pl.lit("1 Tariff more than 22% below last concession price"))
        .when(g < -0.05).then(pl.lit("2 Tariff 5% to 22% below"))
        .when(g < 0.05).then(pl.lit("3 within 5%"))
        .otherwise(pl.lit("4 Tariff more than 5% above"))), "group")
    res["ssp_live_for_molecule"] = table(new, pl.when(pl.col("ssp_live_t") > 0).then(pl.lit("yes")).otherwise(pl.lit("no")), "group")
    feed = new.filter(pl.col("msn_3").is_not_null())
    res["supply_notification_last_3_months"] = {"months": [str(feed["month"].min()), str(feed["month"].max())],
                                                "rows": table(feed, pl.when(pl.col("msn_3") > 0).then(pl.lit("yes")).otherwise(pl.lit("no")), "group")}
    res["recall_notice_last_12_months"] = table(feed, pl.when(pl.col("recall_12") > 0).then(pl.lit("yes")).otherwise(pl.lit("no")), "group")
    n = pl.col("n_suppliers_generic_2026")
    res["suppliers_snapshot_2026"] = table(new.filter(n.is_not_null() & (pl.col("category") != "C")), (
        pl.when(n <= 1).then(pl.lit("1 none or one")).when(n <= 3).then(pl.lit("2 two or three"))
        .when(n <= 7).then(pl.lit("3 four to seven")).otherwise(pl.lit("4 eight or more"))), "group")
    res["on_us_fda_shortage_list_snapshot"] = table(new, pl.when(pl.col("fda_listed_t") > 0).then(pl.lit("yes")).otherwise(pl.lit("no")), "group")
    res["by_month_predicted"] = table(new, pl.col("target_moy"), "month_of_year")
    res["category_m_by_reset_cycle"] = table(new.filter(pl.col("category") == "M"), (
        pl.when(pl.col("catm_reset_next") == 1).then(pl.lit("1 quarterly reset month (Jan, Apr, Jul, Oct)"))
        .otherwise(pl.lit("2 other months"))), "group")
    out = AUDIT / "p8_findings.json"
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, indent=1))
    tmp.replace(out)
    print(json.dumps(res, indent=0))


if __name__ == "__main__":
    main()
