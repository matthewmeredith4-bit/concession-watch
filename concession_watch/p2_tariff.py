"""Phase 2 step: every monthly Drug Tariff Part VIIIA file -> data/stage/tariff.parquet.

One row per pack (VMPP) per Tariff month: name, pack size, unit, category, basic price.
Run: python -m concession_watch.p2_tariff
"""
from __future__ import annotations

import polars as pl

from . import sources as S
from .fetch import SW

OUT = SW / "data" / "stage" / "tariff.parquet"


def main():
    files = S.tariff_files()
    by_month: dict = {}
    for f in files:  # prefer csv, then xlsx
        if f["month"] not in by_month or f["ext"] == "csv":
            by_month[f["month"]] = f
    frames, failed = [], []
    for month, f in sorted(by_month.items()):
        df = None
        for cand in [f] + [x for x in files if x["month"] == month and x["url"] != f["url"]]:
            try:
                d = S.read_tariff(cand["url"])
            except Exception as e:
                print("unreadable", month, cand["ext"], repr(e)[:100], flush=True)
                continue
            # some csv exports hold the SNOMED codes in scientific notation: reject those
            ok = d["vmpp"].str.contains(r"^\d{8,18}(\.0)?$").mean()
            if d.height and ok > 0.995:
                df, f = d, cand
                break
            print("rejected", month, cand["ext"], "valid codes", round(ok, 3), flush=True)
        if df is None:
            failed.append(str(month))
            continue
        frames.append(df.with_columns(pl.lit(month).alias("month"), pl.lit(f["url"]).alias("source_url")))
        print(month, df.height, flush=True)
    t = pl.concat(frames, how="diagonal")
    t = t.with_columns(
        pl.col("price_pence").str.replace_all(",", "").cast(pl.Float64, strict=False).alias("price_pence"),
        pl.col("pack_size").str.replace_all(",", "").cast(pl.Float64, strict=False).alias("pack_size"),
        pl.col("category").str.extract(r"Category\s+([A-Z])").alias("category"),
        pl.col("vmpp").str.replace(r"\.0$", ""), pl.col("vmp").str.replace(r"\.0$", ""),
    ).select("month", "vmpp", "vmp", "medicine", "pack_size", "unit", "category", "price_pence", "source_url")
    tmp = OUT.with_suffix(".parquet.tmp")
    t.write_parquet(tmp, compression="zstd")
    tmp.replace(OUT)
    print("DONE rows", t.height, "months", t["month"].n_unique(), "failed", failed, flush=True)
    print(t.null_count().row(0, named=True))
    print("dup vmpp-month:", t.height - t.select("month", "vmpp").unique().height)


if __name__ == "__main__":
    main()
