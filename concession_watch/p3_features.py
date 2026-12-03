"""Phase 3: features for "will this pack get a price concession next month?".

One row per pack per month t, describing what is public once month t's final concession
list is out and the Drug Tariff for month t+1 has been published (the Tariff for a month is
published before that month starts). Prescribing data arrives two to three months late, so
every volume or paid-price feature is taken from month t-3 or earlier (VOLUME_LAG).

`build(panel)` is pure: tests/test_p3.py rebuilds it from a panel truncated at a month T and
checks the rows for T are unchanged (no look-ahead), and runs a shuffled-date canary.
Run: python -m concession_watch.p3_features
"""
from __future__ import annotations

import math
from datetime import date

import polars as pl

from .fetch import SW

OUT = SW / "data" / "features.parquet"
VOLUME_LAG = 3          # months between a prescribing month and its publication (measured: 2-3)
FIRST_REAL_TARIFF = date(2019, 10, 1)

HISTORY = ["conc_t", "conc_l1", "conc_l2", "conc_cnt3", "conc_cnt6", "conc_cnt12", "conc_cnt24", "conc_streak",
           "months_since_conc", "uplift_last", "sib_conc_t", "sib_conc_cnt3", "mkt_conc_share_t", "mkt_conc_share_l1",
           "cat_conc_share_t"]
TARIFF = ["log_price", "log_unit_price", "cat_A", "cat_C", "cat_M", "in_tariff_next", "cat_changes_next",
          "d_next", "d1", "d3", "d6", "d12", "dn3", "dn6", "dn12", "next_vs_min12", "next_vs_max12", "n_packs_vtm"]
VOLUME = ["log_items_l3", "items_g3", "items_g12", "generic_share_l3", "paid_over_tariff_l3", "brand_ratio_l3",
          "log_nic_l3"]
SEASON = ["moy_sin", "moy_cos"]
ALL = HISTORY + TARIFF + VOLUME + SEASON
# same information, but concession history only up to month t-1 (if month t's list is not yet final)
STRICT_DROP = ["conc_t", "sib_conc_t", "mkt_conc_share_t", "cat_conc_share_t"]


def _lag(df: pl.DataFrame, cols: list[str], k: int, suffix: str | None = None) -> pl.DataFrame:
    """Values of `cols` for the same pack k months earlier (k < 0: later), joined by calendar month."""
    suffix = suffix or (f"_l{k}" if k > 0 else f"_n{-k}")
    off = f"{k}mo" if k > 0 else f"-{-k}mo"
    other = df.select("vmpp", pl.col("month").dt.offset_by(off), *[pl.col(c).alias(c + suffix) for c in cols])
    return df.join(other, on=["vmpp", "month"], how="left")


def build(panel: pl.DataFrame) -> pl.DataFrame:
    p = panel.select(
        "month", "vmpp", "name", "vtm_name", "bnf_code", "family_bnf", "pack_size", "category", "spine_source",
        "price_source", "tariff_price_pence", "price_pence", "conceded", "concession_pence", "items", "family_items",
        "nic_gbp", "family_nic_gbp", "family_quantity", "quantity", "paid_price_pence", "takeda_family",
        "y_next1", "y_next3").sort("vmpp", "month")
    p = p.with_columns(pl.col("conceded").cast(pl.Int8).alias("c"),
                       pl.col("vtm_name").fill_null(pl.col("name")).alias("vtm"))

    # ---- concession history (through month t) ----
    for k in range(1, 24):
        p = _lag(p, ["c"], k)
    lags = [pl.col("c")] + [pl.col(f"c_l{k}").fill_null(0) for k in range(1, 24)]
    streak = pl.lit(0)
    for e in reversed(lags[:12]):
        streak = pl.when(e == 1).then(streak + 1).otherwise(0)
    since = pl.lit(None, dtype=pl.Int32)
    for k in reversed(range(24)):
        since = pl.when(lags[k] == 1).then(k).otherwise(since)
    p = p.with_columns(
        pl.col("c").alias("conc_t"), lags[1].alias("conc_l1"), lags[2].alias("conc_l2"),
        pl.sum_horizontal(lags[:3]).alias("conc_cnt3"), pl.sum_horizontal(lags[:6]).alias("conc_cnt6"),
        pl.sum_horizontal(lags[:12]).alias("conc_cnt12"), pl.sum_horizontal(lags[:24]).alias("conc_cnt24"),
        streak.alias("conc_streak"), since.alias("months_since_conc"))
    p = p.drop([f"c_l{k}" for k in range(1, 24)])
    # size of the most recent concession uplift within the last 12 months (concession / Tariff price)
    p = p.with_columns(pl.when(pl.col("conceded") & (pl.col("tariff_price_pence") > 0))
                       .then(pl.col("concession_pence") / pl.col("tariff_price_pence")).alias("uplift"))
    for k in range(1, 12):
        p = _lag(p, ["uplift"], k)
    p = p.with_columns(pl.coalesce(["uplift"] + [f"uplift_l{k}" for k in range(1, 12)]).alias("uplift_last"))
    p = p.drop([f"uplift_l{k}" for k in range(1, 12)])
    # siblings: other packs of the same molecule; market: all packs; category: same category
    sib = p.group_by("month", "vtm").agg(pl.col("c").sum().alias("vtm_c"), pl.len().alias("n_packs_vtm"))
    p = p.join(sib, on=["month", "vtm"], how="left").with_columns((pl.col("vtm_c") - pl.col("c")).alias("sib_conc_t"))
    p = _lag(p, ["sib_conc_t"], 1)
    p = _lag(p, ["sib_conc_t"], 2)
    p = p.with_columns(pl.sum_horizontal("sib_conc_t", pl.col("sib_conc_t_l1").fill_null(0),
                                         pl.col("sib_conc_t_l2").fill_null(0)).alias("sib_conc_cnt3"))
    mk = p.group_by("month").agg(pl.col("c").mean().alias("mkt_conc_share_t")).sort("month").with_columns(
        pl.col("mkt_conc_share_t").shift(1).alias("mkt_conc_share_l1"))
    ck = p.group_by("month", "category").agg(pl.col("c").mean().alias("cat_conc_share_t"))
    p = p.join(mk, on="month", how="left").join(ck, on=["month", "category"], how="left")

    # ---- Tariff price path (real Tariff files only; the price for t+1 is already published) ----
    p = p.with_columns(pl.when(pl.col("tariff_price_pence") > 0).then(pl.col("tariff_price_pence").log()).alias("lp"),
                       pl.col("category").alias("cat"))
    p = _lag(p, ["lp", "cat"], -1)
    for k in (1, 2, 3, 5, 6, 11, 12):
        p = _lag(p, ["lp"], k)
    hist = [f"lp_l{k}" for k in (1, 2, 3, 5, 6, 11)]
    for k in (4, 7, 8, 9, 10):
        p = _lag(p, ["lp"], k)
        hist.append(f"lp_l{k}")
    p = p.with_columns(
        pl.col("lp").alias("log_price"),
        (pl.col("lp") - pl.col("pack_size").log()).alias("log_unit_price"),
        (pl.col("cat") == "A").cast(pl.Int8).alias("cat_A"), (pl.col("cat") == "C").cast(pl.Int8).alias("cat_C"),
        (pl.col("cat") == "M").cast(pl.Int8).alias("cat_M"),
        pl.col("lp_n1").is_not_null().cast(pl.Int8).alias("in_tariff_next"),
        (pl.col("cat_n1").is_not_null() & (pl.col("cat_n1") != pl.col("cat"))).cast(pl.Int8).alias("cat_changes_next"),
        (pl.col("lp_n1") - pl.col("lp")).alias("d_next"), (pl.col("lp") - pl.col("lp_l1")).alias("d1"),
        (pl.col("lp") - pl.col("lp_l3")).alias("d3"), (pl.col("lp") - pl.col("lp_l6")).alias("d6"),
        (pl.col("lp") - pl.col("lp_l12")).alias("d12"), (pl.col("lp_n1") - pl.col("lp_l2")).alias("dn3"),
        (pl.col("lp_n1") - pl.col("lp_l5")).alias("dn6"), (pl.col("lp_n1") - pl.col("lp_l11")).alias("dn12"),
        (pl.col("lp_n1") - pl.min_horizontal(["lp"] + hist)).alias("next_vs_min12"),
        (pl.col("lp_n1") - pl.max_horizontal(["lp"] + hist)).alias("next_vs_max12"))

    # ---- prescribing (published late: month t-3 and earlier only) ----
    L = VOLUME_LAG
    p = p.with_columns(
        pl.when(pl.col("family_quantity") > 0).then(pl.col("family_nic_gbp") / pl.col("family_quantity")).alias("fam_unit"),
        pl.when(pl.col("quantity") > 0).then(pl.col("nic_gbp") / pl.col("quantity")).alias("gen_unit"))
    vcols = ["family_items", "items", "family_nic_gbp", "paid_price_pence", "tariff_price_pence", "fam_unit", "gen_unit",
             "family_quantity", "quantity", "nic_gbp"]
    p = _lag(p, vcols, L)
    p = _lag(p, ["family_items"], L + 3)
    p = _lag(p, ["family_items"], L + 12)
    # brand price per unit at t-L: cost of the non-generic part of the family / its quantity
    bq = pl.col(f"family_quantity_l{L}") - pl.col(f"quantity_l{L}").fill_null(0)
    bn = pl.col(f"family_nic_gbp_l{L}") - pl.col(f"nic_gbp_l{L}").fill_null(0)
    p = p.with_columns(
        (pl.col(f"family_items_l{L}") + 1).log().alias("log_items_l3"),
        ((pl.col(f"family_items_l{L}") + 1) / (pl.col(f"family_items_l{L + 3}") + 1)).log().alias("items_g3"),
        ((pl.col(f"family_items_l{L}") + 1) / (pl.col(f"family_items_l{L + 12}") + 1)).log().alias("items_g12"),
        (pl.col(f"items_l{L}").fill_null(0) / pl.col(f"family_items_l{L}")).alias("generic_share_l3"),
        (pl.col(f"paid_price_pence_l{L}") / pl.col(f"tariff_price_pence_l{L}")).alias("paid_over_tariff_l3"),
        pl.when((bq > 0) & (bn > 0) & (pl.col("tariff_price_pence") > 0))
        .then((pl.col("tariff_price_pence") / 100 / pl.col("pack_size")) / (bn / bq)).alias("brand_ratio_l3"),
        (pl.col(f"family_nic_gbp_l{L}") + 1).log().alias("log_nic_l3"))

    # ---- season of the month being predicted ----
    nm = pl.col("month").dt.offset_by("1mo").dt.month()
    p = p.with_columns((nm * 2 * math.pi / 12).sin().alias("moy_sin"), (nm * 2 * math.pi / 12).cos().alias("moy_cos"))

    keep = ["month", "vmpp", "name", "vtm_name", "category", "spine_source", "takeda_family", "tariff_price_pence",
            "conceded", "y_next1", "y_next3"] + ALL
    return p.select(keep)


def main():
    panel = pl.read_parquet(SW / "data" / "panel.parquet")
    f = build(panel)
    tmp = OUT.with_suffix(".parquet.tmp")
    f.write_parquet(tmp, compression="zstd")
    tmp.replace(OUT)
    m = f.filter((pl.col("spine_source") == "tariff_file") & (pl.col("month") >= FIRST_REAL_TARIFF) & ~pl.col("takeda_family"))
    print("rows", f.height, "model rows", m.height, "size", OUT.stat().st_size)
    print("base rate y_next1", round(m["y_next1"].mean(), 4), "y_next3", round(m["y_next3"].mean(), 4))
    print({c: round(1 - m[c].null_count() / m.height, 3) for c in ALL})


if __name__ == "__main__":
    main()
