"""Phase 2 measurements for reports/P2_panel.md -> data/audit/p2_metrics.json (+ hand-check sample).

Run: python -m concession_watch.p2_report
"""
from __future__ import annotations

import json
from datetime import date

import polars as pl

from .fetch import SW

STAGE = SW / "data" / "stage"
OUT = SW / "data" / "audit" / "p2_metrics.json"


def main():
    p = pl.read_parquet(SW / "data" / "panel.parquet")
    conc = pl.read_parquet(STAGE / "concessions.parquet")
    tariff = pl.read_parquet(STAGE / "tariff.parquet")
    m: dict = {}
    yr = pl.col("month").dt.year().alias("year")

    m["panel"] = {"rows": p.height, "packs": p["vmpp"].n_unique(), "months": p["month"].n_unique(),
                  "from": str(p["month"].min()), "to": str(p["month"].max()),
                  "takeda_family_packs": p.filter("takeda_family")["vmpp"].n_unique(),
                  "takeda_family_rows": p.filter("takeda_family").height,
                  "cat_by_latest_month": dict(p.filter(pl.col("month") == p["month"].max()).group_by("category").len().rows()),
                  "by_spine_source": dict(p.group_by("spine_source").len().rows()),
                  "by_price_source": {str(k): v for k, v in p.group_by("price_source").len().rows()}}
    m["rows_by_year"] = {str(y): {"rows": r, "packs": k, "conceded_rows": c} for y, r, k, c in p.group_by(yr).agg(
        pl.len(), pl.col("vmpp").n_unique(), pl.col("conceded").sum()).sort("year").rows()}

    # join rate: concession lines whose pack is in the Tariff for that month
    ever = set(tariff["vmpp"])
    file_months = set(tariff["month"])
    in_file = tariff.select("month", "vmpp", pl.lit(True).alias("in_file"))
    in_spine = p.filter(pl.col("spine_source") != "concession_only").select("month", "vmpp", pl.lit(True).alias("in_spine"))
    c = conc.join(in_file, on=["month", "vmpp"], how="left").join(in_spine, on=["month", "vmpp"], how="left").with_columns(
        pl.col("vmpp").is_not_null().alias("coded"), pl.col("vmpp").is_in(list(ever)).alias("ever_in_tariff"),
        pl.col("month").is_in(list(file_months)).alias("file_month"),
        pl.col("in_file").fill_null(False), pl.col("in_spine").fill_null(False))
    c = c.filter(pl.col("month") <= p["month"].max())
    jr = c.group_by(yr).agg(
        pl.len().alias("lines"), pl.col("coded").mean().round(4).alias("coded"),
        pl.col("ever_in_tariff").mean().round(4).alias("pack_ever_in_tariff"),
        pl.col("in_spine").mean().round(4).alias("matched_to_panel_pack_that_month"),
        pl.col("file_month").sum().alias("lines_in_file_months"),
        (pl.col("in_file") & pl.col("file_month")).sum().alias("matched_in_file_months")).sort("year")
    m["join_rate_by_year"] = {str(r["year"]): {k: v for k, v in r.items() if k != "year"} for r in jr.to_dicts()}
    fm = c.filter("file_month")
    m["join_rate_file_months_overall"] = round(fm["in_file"].mean(), 4)
    miss = fm.filter(~pl.col("in_file")).group_by("drug", "pack_size").agg(pl.len().alias("n"), pl.col("month").min().alias("first")).sort("n", descending=True)
    m["unmatched_in_file_months_top"] = [[d, ps, n, str(f)] for d, ps, n, f in miss.head(12).rows()]
    m["unmatched_in_file_months_distinct"] = miss.height

    # coverage per field
    cov = {}
    for col in ("price_pence", "tariff_price_pence", "category", "bnf_code", "items", "family_items", "paid_price_pence", "n_suppliers_generic_2026", "y_next1", "y_next3"):
        cov[col] = {"all": round(1 - p[col].null_count() / p.height, 4)}
        for name, f in (("2014_2019_09", pl.col("month") < date(2019, 10, 1)), ("2019_10_on", pl.col("month") >= date(2019, 10, 1))):
            q = p.filter(f)
            cov[col][name] = round(1 - q[col].null_count() / q.height, 4)
    m["coverage"] = cov
    m["reasons"] = {r: {str(k): v for k, v in p.filter(pl.col(r).is_not_null()).group_by(r).len().rows()}
                    for r in ("price_reason", "category_reason", "volume_reason", "map_reason")}

    # is the EPD/PCA implied price a fair stand-in for the Tariff price?
    v = p.filter((pl.col("spine_source") == "tariff_file") & pl.col("paid_price_pence").is_not_null()
                 & (pl.col("tariff_price_pence") > 0) & (pl.col("items") >= 100)).with_columns(
        (pl.col("paid_price_pence") / pl.col("tariff_price_pence")).alias("ratio"),
        (pl.col("concession_pence") / pl.col("tariff_price_pence")).alias("conc_ratio"))
    def summ(q):
        if q.height == 0:
            return None
        e = (q["ratio"] - 1).abs()
        return {"n": q.height, "median_ratio": round(q["ratio"].median(), 4), "within_2pct": round((e <= 0.02).mean(), 4),
                "within_10pct": round((e <= 0.10).mean(), 4)}
    val = {}
    for src in ("epd", "pca"):
        q = v.filter(pl.col("volume_source") == src)
        val[src] = {"not_conceded": summ(q.filter(~pl.col("conceded"))), "conceded": summ(q.filter("conceded"))}
        for cat in ("A", "C", "M"):
            val[src][f"not_conceded_cat_{cat}"] = summ(q.filter(~pl.col("conceded") & (pl.col("category") == cat)))
        cq = q.filter("conceded")
        if cq.height:
            # in concession months, does the implied price sit at the Tariff price or the concession price?
            val[src]["conceded_closer_to_concession_price"] = round(
                ((cq["ratio"] - cq["conc_ratio"]).abs() < (cq["ratio"] - 1).abs()).mean(), 4)
    m["implied_price_validation"] = val

    # 20 random concession-to-pack matches for hand checking (12 name-matched 2014-2019, 8 coded)
    cc = conc.filter(pl.col("vmpp").is_not_null()).join(
        p.select("month", "vmpp", "name", pl.col("pack_size").alias("panel_pack_size"), "dmd_pack_desc", "price_pence",
                 "price_source", "category", "spine_source", "takeda_family"), on=["month", "vmpp"], how="left")
    cc = cc.filter(~pl.col("takeda_family").fill_null(False))
    hc = pl.concat([cc.filter(pl.col("source") == "cpe_html").sample(12, seed=20261116),
                    cc.filter(pl.col("source") == "cpe_xlsx").sample(8, seed=20261116)])
    hc = hc.select("month", "drug", "pack_size_raw", "concession_pence", "match_method", "vmpp", "name",
                   "panel_pack_size", "dmd_pack_desc", "price_pence", "price_source", "category", "spine_source")
    hc.write_csv(SW / "data" / "audit" / "p2_handcheck_sample.csv")

    OUT.write_text(json.dumps(m, indent=1, default=str))
    print(json.dumps({k: m[k] for k in ("panel", "join_rate_file_months_overall", "coverage", "implied_price_validation")}, indent=0, default=str))


if __name__ == "__main__":
    main()
