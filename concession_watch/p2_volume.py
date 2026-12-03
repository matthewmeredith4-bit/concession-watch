"""Phase 2 step: national monthly prescribing totals by BNF presentation.

EPD for Jan 2014 – Dec 2020, PCA from Jan 2021 (plus three EPD overlap months for a
consistency check). Output: data/stage/volume.parquet.
Run: python -m concession_watch.p2_volume
"""
from __future__ import annotations

from datetime import date

import polars as pl

from . import sources as S
from .fetch import SW

OUT = SW / "data" / "stage" / "volume.parquet"
OVERLAP = (202101, 202306, 202506)


def months(first: int, last: int):
    y, m = divmod(first, 100)
    while y * 100 + m <= last:
        yield y * 100 + m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def main():
    pca_names = sorted(r["name"] for r in S.ckan_resources("prescription-cost-analysis-pca-monthly-data"))
    pca_last = int(pca_names[-1].split("_")[1])
    frames, failed = [], []
    jobs = [("epd", ym) for ym in months(201401, 202012)] + [("epd", ym) for ym in OVERLAP] \
        + [("pca", ym) for ym in months(202101, pca_last)]
    for src, ym in jobs:
        try:
            recs = S.epd_national(ym) if src == "epd" else S.pca_national(ym)
        except Exception as e:
            failed.append((src, ym, repr(e)[:120]))
            print("FAIL", src, ym, repr(e)[:120], flush=True)
            continue
        code = "BNF_CODE" if src == "epd" else "BNF_PRESENTATION_CODE"
        df = pl.DataFrame(recs, infer_schema_length=None).select(
            pl.lit(date(ym // 100, ym % 100, 1)).alias("month"), pl.lit(src).alias("source"),
            pl.col(code).alias("bnf_code"), pl.col("ITEMS").cast(pl.Float64).alias("items"),
            pl.col("QTY").cast(pl.Float64).alias("quantity"), pl.col("NIC").cast(pl.Float64).alias("nic_gbp"))
        frames.append(df)
        print(src, ym, df.height, flush=True)
    out = pl.concat(frames)
    tmp = OUT.with_suffix(".parquet.tmp")
    out.write_parquet(tmp, compression="zstd")
    tmp.replace(OUT)
    print("DONE rows", out.height, "failed", failed, flush=True)


if __name__ == "__main__":
    main()
