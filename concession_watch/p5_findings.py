"""Phase 5: descriptive numbers behind the findings Doc (no model, no holdout rescoring).

Rates of NEW concessions next month (packs not on concession in month t), real-Tariff months,
Takeda-family packs excluded, by simple public signals.

    uv run python -m concession_watch.p5_findings
"""
from __future__ import annotations

import json

import polars as pl

from . import p3_features as F
from . import takeda
from .fetch import SW

OUT = SW / "data" / "audit" / "p5_findings.json"


def table(df: pl.DataFrame, expr: pl.Expr, name: str) -> list[dict]:
    return (df.with_columns(expr.alias(name)).group_by(name)
            .agg(pl.len().alias("pack_months"), pl.col("y_next1").sum().alias("new_concessions"),
                 (pl.col("y_next1").mean() * 100).round(2).alias("rate_pct"))
            .sort(name).to_dicts())


def main():
    f = pl.read_parquet(F.OUT).filter((pl.col("spine_source") == "tariff_file") & (pl.col("month") >= F.FIRST_REAL_TARIFF)
                                      & pl.col("y_next1").is_not_null())
    f = takeda.publishable(f).with_columns(pl.col("y_next1").cast(pl.Int8))
    new = f.filter(pl.col("conc_t") == 0)
    res = {"rows_all": f.height, "rows_not_on_concession": new.height,
           "months": [str(f["month"].min()), str(f["month"].max())],
           "base_rate_new_pct": round(new["y_next1"].mean() * 100, 2),
           "rollover_share_pct": round(f.filter(pl.col("y_next1") == 1)["conc_t"].mean() * 100, 1),
           "stay_on_rate_pct": round(f.filter(pl.col("conc_t") == 1)["y_next1"].mean() * 100, 1)}
    d = pl.col("d_next")
    res["by_next_month_tariff_change"] = table(new.filter(d.is_not_null()), (
        pl.when(d <= -0.20).then(pl.lit("1 cut of 20% or more"))
        .when(d <= -0.05).then(pl.lit("2 cut of 5% to 20%"))
        .when(d < 0.05).then(pl.lit("3 within 5%"))
        .when(d < 0.20).then(pl.lit("4 rise of 5% to 20%"))
        .otherwise(pl.lit("5 rise of 20% or more"))), "tariff_change")
    m = pl.col("months_since_conc")
    res["by_months_since_last_concession"] = table(new, (
        pl.when(m.is_null()).then(pl.lit("5 never (since 2014)"))
        .when(m <= 1).then(pl.lit("1 last month"))
        .when(m <= 3).then(pl.lit("2 2-3 months ago"))
        .when(m <= 12).then(pl.lit("3 4-12 months ago"))
        .otherwise(pl.lit("4 over a year ago"))), "last_concession")
    res["by_category"] = table(new, pl.col("category"), "category")
    b = pl.col("brand_ratio_l3")
    res["by_generic_price_as_share_of_brand"] = table(new.filter(b.is_not_null()), (
        pl.when(b < 0.01).then(pl.lit("1 under 1%"))
        .when(b <= 0.07).then(pl.lit("2 1% to 7% (WaveData band)"))
        .when(b <= 0.20).then(pl.lit("3 7% to 20%"))
        .when(b <= 0.50).then(pl.lit("4 20% to 50%"))
        .otherwise(pl.lit("5 over 50%"))), "generic_share_of_brand_price")
    res["brand_ratio_coverage_pct"] = round((1 - new["brand_ratio_l3"].null_count() / new.height) * 100, 1)
    # concentration: how few packs account for the concession-months
    c = f.filter(pl.col("conc_t") == 1).group_by("vmpp").agg(pl.len().alias("n")).sort("n", descending=True)
    tot = c["n"].sum()
    res["concentration"] = {"packs_ever_conceded": c.height, "packs_in_panel": f["vmpp"].n_unique(),
                            "concession_months": int(tot),
                            "share_from_top_100_packs_pct": round(c.head(100)["n"].sum() / tot * 100, 1)}
    by_year = (f.with_columns(pl.col("month").dt.year().alias("year")).group_by("year")
               .agg(pl.col("conc_t").sum().alias("concession_months"),
                    pl.col("conc_t").sum().truediv(pl.col("month").n_unique()).round(0).alias("per_month")).sort("year"))
    res["concessions_by_year"] = by_year.to_dicts()
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, indent=1))
    tmp.replace(OUT)
    print(json.dumps(res, indent=0))


if __name__ == "__main__":
    main()
