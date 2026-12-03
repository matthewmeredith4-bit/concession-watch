"""Phase 3: what price concessions cost the NHS in England, by year.

Method A (list prices): for each presentation-month with a concession,
    extra cost = quantity dispensed x (concession price - Tariff price) per unit.
Method B (what was paid): extra cost = recorded cost (NIC) - quantity x Tariff price per unit,
    using the Phase 2 finding that recorded cost already reflects the concession price.
Both need a real Tariff price, so they run from Oct 2019. For Jan 2014 - Sep 2019 an estimate
(method A only) carries forward the pack's last non-concession stand-in price; it is labelled
as an estimate. Quantities are for generically written prescriptions of the presentation.
Takeda-family packs are excluded, so totals are slightly understated.
Run: python -m concession_watch.p3_cost
"""
from __future__ import annotations

import json
from datetime import date

import polars as pl

from . import takeda
from .fetch import SW

OUT = SW / "data" / "audit" / "p3_cost.json"


def main():
    p = pl.read_parquet(SW / "data" / "panel.parquet")
    last_vol = p.filter(pl.col("items").is_not_null())["month"].max()
    n_flagged = p.filter(pl.col("conceded") & pl.col("takeda_family")).height
    p = takeda.publishable(p).sort("vmpp", "month")
    # reference price: real Tariff price, else the last non-concession stand-in price (within 12 months)
    p = p.with_columns(pl.when(~pl.col("conceded")).then(pl.col("price_pence")).alias("ref"))
    p = p.with_columns(pl.col("ref").forward_fill(limit=12).over("vmpp").alias("ref_ff"))
    c = p.filter(pl.col("conceded") & (pl.col("month") <= last_vol)).with_columns(
        pl.coalesce("tariff_price_pence", "ref_ff").alias("base_pence"),
        pl.when(pl.col("tariff_price_pence").is_not_null()).then(pl.lit("tariff_file")).otherwise(pl.lit("carried_forward")).alias("base_source"))
    c = c.with_columns(((pl.col("concession_pence") - pl.col("base_pence")) / pl.col("pack_size") / 100).alias("uplift_unit_gbp"),
                       (pl.col("base_pence") / pl.col("pack_size") / 100).alias("base_unit_gbp"))
    usable = c.filter(pl.col("uplift_unit_gbp").is_not_null() & pl.col("quantity").is_not_null() & pl.col("bnf_code").is_not_null())
    # one row per presentation-month: several conceded packs of one presentation share its quantity
    g = usable.group_by("month", "bnf_code").agg(
        pl.col("quantity").first(), pl.col("nic_gbp").first(), pl.col("uplift_unit_gbp").mean(),
        pl.col("base_unit_gbp").mean(), pl.col("base_source").first(), pl.col("name").first(), pl.len().alias("packs"))
    g = g.with_columns((pl.col("quantity") * pl.col("uplift_unit_gbp")).alias("extra_a"),
                       (pl.col("nic_gbp") - pl.col("quantity") * pl.col("base_unit_gbp")).alias("extra_b"),
                       pl.col("month").dt.year().alias("year"))
    by_year = g.group_by("year").agg(
        pl.col("extra_a").sum().alias("method_a_gbp"),
        pl.col("extra_b").filter(pl.col("base_source") == "tariff_file").sum().alias("method_b_gbp_real_tariff_months"),
        pl.col("extra_a").filter(pl.col("base_source") == "tariff_file").sum().alias("method_a_gbp_real_tariff_months"),
        (pl.col("base_source") == "tariff_file").mean().alias("share_rows_real_tariff"),
        pl.len().alias("presentation_months"), pl.col("month").n_unique().alias("months")).sort("year")
    fy = g.with_columns(pl.when(pl.col("month").dt.month() >= 4).then(pl.col("year")).otherwise(pl.col("year") - 1).alias("fy"))
    by_fy = fy.group_by("fy").agg(pl.col("extra_a").sum(), pl.col("month").n_unique().alias("months")).sort("fy")
    top = g.filter(pl.col("month") >= date(2025, 9, 1)).group_by("name").agg(pl.col("extra_a").sum()).sort("extra_a", descending=True).head(10)
    takeda.assert_no_leak(top["name"].to_list())
    res = {"volume_to": str(last_vol), "concession_rows": c.height, "rows_costed": usable.height,
           "rows_not_costed": {"no_reference_price": c.filter(pl.col("uplift_unit_gbp").is_null()).height,
                               "no_volume": c.filter(pl.col("uplift_unit_gbp").is_not_null() & pl.col("quantity").is_null()).height},
           "takeda_family_concession_rows_excluded": n_flagged,
           "by_year": [{k: (round(v, 3) if k.startswith("share") else round(v) if isinstance(v, float) else v) for k, v in r.items()} for r in by_year.to_dicts()],
           "by_financial_year_method_a": [{"fy": f"{r['fy']}/{str(r['fy'] + 1)[2:]}", "gbp": round(r["extra_a"]), "months": r["months"]} for r in by_fy.to_dicts()],
           "top10_last_12_months_method_a": [{"name": n, "gbp": round(v)} for n, v in top.rows()]}
    real = g.filter(pl.col("base_source") == "tariff_file")
    res["fy_2019_20_real_tariff_months_only_gbp"] = round(real.filter(
        (pl.col("month") >= date(2019, 10, 1)) & (pl.col("month") <= date(2020, 3, 1)))["extra_a"].sum())
    monthly = real.group_by("month").agg(pl.col("extra_a").sum()).sort("month")
    (OUT.parent / "p3_cost_monthly.json").write_text(json.dumps({str(m): round(v) for m, v in monthly.rows()}, indent=0))
    OUT.write_text(json.dumps(res, indent=1))
    for r in res["by_year"]:
        print(r)
    print(res["rows_not_costed"], res["rows_costed"], res["concession_rows"])
    print(res["by_financial_year_method_a"])
    print(res["top10_last_12_months_method_a"][:5])


if __name__ == "__main__":
    main()
