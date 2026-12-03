"""Phase 2: build data/panel.parquet, one row per pack (VMPP) per month, Jan 2014 – latest Tariff.

Spine
  * months with a real Part VIIIA file ("tariff_file"): the packs in that file.
  * months without one (Jan 2014 – Sep 2019, bar four 2015 months): packs present in both
    the nearest earlier and nearest later file ("bracketed"); before the first file, packs in
    the first file ("backcast"). Price there is implied from EPD (NIC / quantity x pack size)
    and flagged; category is carried only when both bracketing files agree.
  * a concession for a pack not otherwise in the month is added as "concession_only".
Nothing is filled from memory: every blank has a reason code in price_reason / category_reason.
Run: python -m concession_watch.p2_panel
"""
from __future__ import annotations

import json
from datetime import date

import polars as pl

from . import sources as S
from . import takeda
from .fetch import SW

STAGE = SW / "data" / "stage"
OUT = SW / "data" / "panel.parquet"
FIRST = date(2014, 1, 1)


def generic_equivalent(code: str | None) -> str | None:
    """BNF code of the generic presentation a (branded or generic) BNF code belongs to."""
    if not code or len(code) != 15:
        return None
    return code[:9] + "AA" + code[13:15] + code[13:15]


def pack_dim(tariff: pl.DataFrame, conc: pl.DataFrame) -> pl.DataFrame:
    m = S.bnf_snomed_mapping()
    vmpp = m.filter(pl.col("VMP_VMPP_AMP_AMPP") == "VMPP").select(
        pl.col("SNOMED_CODE").alias("vmpp"), pl.col("BNF_CODE").alias("bnf_code"),
        pl.col("VTM_NAME").alias("vtm_name"), pl.col("DMD_PRODUCT_PACK_DESC").alias("dmd_pack_desc"),
    ).unique(subset="vmpp", keep="first")
    amp = m.filter(pl.col("VMP_VMPP_AMP_AMPP") == "AMP").with_columns(
        pl.col("DMD_PRODUCT_DESC").str.extract(r"\(([^()]*)\)\s*$").alias("supplier"),
        pl.col("BNF_CODE").map_elements(generic_equivalent, return_dtype=pl.String).alias("generic_bnf"))
    amp = amp.with_columns(pl.col("supplier").map_elements(takeda.supplier_flag, return_dtype=pl.Boolean).alias("tk"))
    fam = amp.group_by("generic_bnf").agg(
        pl.col("supplier").drop_nulls().n_unique().alias("n_suppliers_family_2026"),
        pl.col("supplier").filter(pl.col("BNF_CODE") == pl.col("generic_bnf")).drop_nulls().n_unique()
        .alias("n_suppliers_generic_2026"),
        pl.col("tk").any().alias("takeda_supplier"))
    names = pl.concat([
        tariff.sort("month").select("vmpp", pl.col("medicine").alias("name"), "pack_size", "unit"),
        conc.filter(pl.col("vmpp").is_not_null()).sort("month").select(
            "vmpp", pl.col("drug").alias("name"), "pack_size", pl.lit(None, dtype=pl.String).alias("unit")),
    ]).group_by("vmpp").agg(pl.col("name").last(), pl.col("pack_size").last(), pl.col("unit").drop_nulls().last())
    vmp = tariff.filter(pl.col("vmp").is_not_null()).group_by("vmpp").agg(pl.col("vmp").last())
    dim = names.join(vmp, on="vmpp", how="left").join(vmpp, on="vmpp", how="left")
    dim = dim.with_columns(pl.col("bnf_code").map_elements(generic_equivalent, return_dtype=pl.String).alias("generic_bnf"))
    dim = dim.join(fam, on="generic_bnf", how="left")
    dim = dim.with_columns(
        pl.struct("name", "vtm_name").map_elements(
            lambda r: takeda.name_flag(r["name"]) or takeda.name_flag(r["vtm_name"]), return_dtype=pl.Boolean
        ).alias("takeda_name"))
    dim = dim.with_columns(
        (pl.col("takeda_name") | pl.col("takeda_supplier").fill_null(False)).alias("takeda_family"),
        pl.when(pl.col("takeda_name")).then(pl.lit("name_list"))
        .when(pl.col("takeda_supplier").fill_null(False)).then(pl.lit("dmd_supplier")).alias("takeda_reason"),
        pl.when(pl.col("bnf_code").is_null()).then(pl.lit("vmpp_not_in_bnf_snomed_map")).alias("map_reason"))
    return dim.drop("takeda_name", "takeda_supplier").rename({"generic_bnf": "family_bnf"})


def spine(tariff: pl.DataFrame, conc: pl.DataFrame) -> pl.DataFrame:
    file_months = sorted(tariff["month"].unique().to_list())
    last = file_months[-1]
    all_months = pl.date_range(FIRST, last, "1mo", eager=True).to_list()
    by_month = {m: tariff.filter(pl.col("month") == m).select("vmpp", "category", "price_pence")
                for m in file_months}
    frames = [tariff.select("month", "vmpp", "category", "price_pence").with_columns(
        pl.lit("tariff_file").alias("spine_source"), pl.lit("tariff_file").alias("price_source"),
        pl.lit("tariff_file").alias("category_source"))]
    for m in all_months:
        if m in by_month:
            continue
        prev = max((f for f in file_months if f < m), default=None)
        nxt = min(f for f in file_months if f > m)
        if prev is None:
            df = by_month[nxt].select("vmpp", "category").with_columns(
                pl.lit("backcast").alias("spine_source"), pl.lit("backcast_from_first_file").alias("category_source"))
        else:
            df = by_month[prev].select("vmpp", pl.col("category").alias("c0")).join(
                by_month[nxt].select("vmpp", pl.col("category").alias("c1")), on="vmpp", how="inner").select(
                "vmpp", pl.when(pl.col("c0") == pl.col("c1")).then(pl.col("c0")).alias("category")).with_columns(
                pl.lit("bracketed").alias("spine_source"),
                pl.when(pl.col("category").is_not_null()).then(pl.lit("same_in_bracketing_files")).alias("category_source"))
        frames.append(df.with_columns(pl.lit(m).alias("month"), pl.lit(None, dtype=pl.Float64).alias("price_pence"),
                                      pl.lit(None, dtype=pl.String).alias("price_source")))
    sp = pl.concat(frames, how="diagonal_relaxed")
    c = conc.filter(pl.col("vmpp").is_not_null() & (pl.col("month") <= last)).select(
        "month", "vmpp", pl.lit(True).alias("conceded"), "concession_pence",
        pl.col("match_method").alias("concession_match"))
    extra = c.join(sp.select("month", "vmpp"), on=["month", "vmpp"], how="anti").select(
        "month", "vmpp", pl.lit("concession_only").alias("spine_source"))
    sp = pl.concat([sp, extra], how="diagonal_relaxed")
    sp = sp.join(c, on=["month", "vmpp"], how="left").with_columns(pl.col("conceded").fill_null(False))
    return sp


def main():
    tariff = pl.read_parquet(STAGE / "tariff.parquet")
    conc = pl.read_parquet(STAGE / "concessions.parquet")
    vol = pl.read_parquet(STAGE / "volume.parquet")
    last_conc = conc["month"].max()

    dim = pack_dim(tariff, conc)
    sp = spine(tariff, conc).join(dim, on="vmpp", how="left")

    # volume: EPD to Dec 2020, PCA from Jan 2021 (one source per month)
    v = vol.filter(((pl.col("source") == "epd") & (pl.col("month") < date(2021, 1, 1)))
                   | ((pl.col("source") == "pca") & (pl.col("month") >= date(2021, 1, 1))))
    v = v.with_columns(pl.col("bnf_code").map_elements(generic_equivalent, return_dtype=pl.String).alias("family_bnf"))
    vf = v.group_by("month", "family_bnf").agg(pl.col("items").sum().alias("family_items"),
                                               pl.col("quantity").sum().alias("family_quantity"),
                                               pl.col("nic_gbp").sum().alias("family_nic_gbp"))
    v = v.group_by("month", "bnf_code").agg(pl.col("items").sum(), pl.col("quantity").sum(),
                                            pl.col("nic_gbp").sum(), pl.col("source").first().alias("volume_source"))
    last_vol = v["month"].max()
    sp = sp.join(v, on=["month", "bnf_code"], how="left").join(vf, on=["month", "family_bnf"], how="left")
    # price actually reimbursed per pack that month, implied from prescribing data. Measured in
    # Phase 2: it equals the Tariff price in ordinary months and the CONCESSION price in
    # concession months, so it stands in for the Tariff price only when no concession applied.
    sp = sp.with_columns(
        pl.when(pl.col("quantity") > 0).then(pl.col("nic_gbp") / pl.col("quantity") * pl.col("pack_size") * 100)
        .alias("paid_price_pence"))
    usable = pl.col("price_pence").is_null() & pl.col("paid_price_pence").is_not_null() & ~pl.col("conceded")
    sp = sp.with_columns(
        pl.when(usable).then(pl.lit("epd_implied")).otherwise(pl.col("price_source")).alias("price_source"),
        pl.when(usable).then(pl.col("paid_price_pence")).otherwise(pl.col("price_pence")).alias("price_pence"),
        pl.col("price_pence").alias("tariff_price_pence"))
    sp = sp.with_columns(
        pl.when(pl.col("price_pence").is_not_null()).then(None)
        .when(pl.col("bnf_code").is_null()).then(pl.lit("no_tariff_file_and_no_bnf_map"))
        .when(pl.col("conceded") & pl.col("paid_price_pence").is_not_null())
        .then(pl.lit("no_tariff_file_and_paid_price_is_concession_price"))
        .otherwise(pl.lit("no_tariff_file_and_no_prescribing")).alias("price_reason"),
        pl.when(pl.col("category").is_not_null()).then(None)
        .when(pl.col("spine_source") == "concession_only").then(pl.lit("pack_not_in_tariff_file_that_month"))
        .otherwise(pl.lit("category_differs_between_bracketing_files")).alias("category_reason"),
        pl.when(pl.col("items").is_null()).then(
            pl.when(pl.col("bnf_code").is_null()).then(pl.lit("no_bnf_map"))
            .when(pl.col("month") > last_vol).then(pl.lit("volume_not_yet_published"))
            .otherwise(pl.lit("no_prescribing_recorded"))).alias("volume_reason"))

    # targets: concession next month, and in any of the next three months
    sp = sp.sort("vmpp", "month")
    key = sp.select("vmpp", "month", "conceded")
    for k in (1, 2, 3):
        shifted = key.with_columns(pl.col("month").dt.offset_by(f"-{k}mo")).rename({"conceded": f"c{k}"})
        sp = sp.join(shifted, on=["vmpp", "month"], how="left")
    sp = sp.with_columns([pl.col(f"c{k}").fill_null(False) for k in (1, 2, 3)])
    sp = sp.with_columns(
        pl.when(pl.col("month").dt.offset_by("1mo") <= last_conc).then(pl.col("c1")).alias("y_next1"),
        pl.when(pl.col("month").dt.offset_by("3mo") <= last_conc).then(pl.col("c1") | pl.col("c2") | pl.col("c3"))
        .alias("y_next3")).drop("c1", "c2", "c3")
    # conceded = false in a month whose list is not yet in the archive means "not known yet"
    sp = sp.with_columns(pl.col("takeda_family").fill_null(False),
                         (pl.col("month") <= last_conc).alias("concession_list_published"))

    assert sp.select("month", "vmpp").is_duplicated().sum() == 0, "duplicate pack-months"
    tmp = OUT.with_suffix(".parquet.tmp")
    sp.sort("month", "vmpp").write_parquet(tmp, compression="zstd")
    tmp.replace(OUT)
    dim.write_parquet(STAGE / "pack_dim.parquet", compression="zstd")
    # committed slice of the volume table: the panel's presentations and their branded equivalents
    fams = {generic_equivalent(c) for c in dim["bnf_code"].drop_nulls().unique()}
    vs = vol.with_columns(pl.col("bnf_code").map_elements(generic_equivalent, return_dtype=pl.String).alias("family_bnf"))
    vs.filter(pl.col("family_bnf").is_in(list(fams))).write_parquet(STAGE / "volume_family.parquet", compression="zstd")
    print("panel rows", sp.height, "packs", sp["vmpp"].n_unique(), "months", sp["month"].n_unique(), OUT.stat().st_size)


if __name__ == "__main__":
    main()
