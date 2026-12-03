"""Phase 2 step: one table of price concessions, Jan 2014 – latest month, keyed by pack (VMPP).

2020 onwards: CPE spreadsheet, which carries the VMPP code.
2014–2019: CPE HTML tables (name and pack size only), matched to a VMPP by exact
normalised name + pack size against three public name lists, in order: the CPE
spreadsheet itself, the Drug Tariff files, the NHSBSA BNF–SNOMED map. No fuzzy matching:
an unmatched line keeps a blank code and reason `no_exact_name_pack_match`.
Output: data/stage/concessions.parquet.  Run: python -m concession_watch.p2_concessions
"""
from __future__ import annotations

import re

import polars as pl

from . import sources as S
from .fetch import SW

STAGE = SW / "data" / "stage"
OUT = STAGE / "concessions.parquet"


def norm_name(s: str) -> str:
    s = (s or "").lower().replace("\xa0", " ").replace("’", "'")
    s = re.sub(r"\(new\)|\*+|†", " ", s)
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"-\s+", "-", s)                                   # "gastro- resistant"
    s = re.sub(r"(\d)\s*mcg\b", r"\1microgram", s)
    s = re.sub(r"(\d)\s+(mg|g|ml|microgram|micrograms|%)(?![a-z])", r"\1\2", s)   # "8 mg" -> "8mg"
    s = re.sub(r"(\d)micrograms\b", r"\1microgram", s)
    s = re.sub(r"\bcaps\b", "capsules", s)
    s = re.sub(r"\btabs\b", "tablets", s)
    s = re.sub(r"\s+", " ", s).strip(" .,;")
    return s


def name_variants(n: str) -> list[str]:
    """Deterministic respellings of a normalised name, tried in order after the name itself."""
    out = [n]
    # "100/25mg tablets" -> "100mg/25mg tablets"; "2.5/20 tablets" -> "2.5mg/20mg tablets"
    m = re.search(r"(\d[\d.]*)/(\d[\d.]*)(mg|microgram|g)?(?=\s)", n)
    if m:
        u = m.group(3) or "mg"
        out.append(n[:m.start()] + f"{m.group(1)}{u}/{m.group(2)}{u}" + n[m.end():])
    # "0.5mg" -> "500microgram"
    m = re.search(r"\b0\.(\d{1,3})mg\b", n)
    if m:
        out.append(n[:m.start()] + f"{int(round(float('0.' + m.group(1)) * 1000))}microgram" + n[m.end():])
    for a, b in ALIASES:
        if a in n:
            out.append(n.replace(a, b))
    return out


# Renamings between the 2014–2019 CPE wording and dm+d wording (public names, same product).
ALIASES = [
    ("perindopril ", "perindopril erbumine "),
    ("vitamin b co strong", "vitamin b compound strong"),
    ("oral soln", "oral solution"),
    ("oral susp ", "oral suspension "),
    (" sf", " sugar free"),
    ("e/c", "gastro-resistant"),
    ("m/r", "modified-release"),
    ("mg capsules", "mg gastro-resistant capsules"),  # e.g. duloxetine; only accepted on an exact unique hit
]


def pack_number(s) -> float | None:
    """Leading number of a pack size ('100ml' -> 100, '28' -> 28); None if there is none."""
    m = re.match(r"\s*([\d,]*\.?\d+)", str(s if s is not None else ""))
    return float(m.group(1).replace(",", "")) if m else None


def price_pence(s) -> float | None:
    m = re.search(r"([\d,]*\.?\d+)", str(s or "").replace("£", ""))
    return round(float(m.group(1).replace(",", "")) * 100, 2) if m else None


def lookups(xlsx: pl.DataFrame) -> list[tuple[str, dict]]:
    out = []
    d = {}
    for name, pack, code in xlsx.select("drug", "pack_size", "vmpp").unique().rows():
        d.setdefault((norm_name(name), float(pack)), set()).add(code)
    out.append(("name_pack_cpe", d))
    t = pl.read_parquet(STAGE / "tariff.parquet").select("medicine", "pack_size", "vmpp").unique()
    d = {}
    for name, pack, code in t.rows():
        d.setdefault((norm_name(name), float(pack)), set()).add(code)
    out.append(("name_pack_tariff", d))
    m = S.bnf_snomed_mapping().filter(pl.col("VMP_VMPP_AMP_AMPP") == "VMPP")
    d = {}
    for name, name2, pack, code in m.select("DMD_PRODUCT_DESC", "BNF_NAME", "PACK", "SNOMED_CODE").rows():
        p = pack_number(pack)
        if p is None:
            continue
        for n in {norm_name(name), norm_name(name2)}:
            d.setdefault((n, p), set()).add(code)
    out.append(("name_pack_dmd", d))
    return out


def main():
    xlsx = S.cpe_archive_xlsx().with_columns(pl.col("pack_size").cast(pl.Float64))
    html = S.cpe_archive_html()
    first_coded = xlsx["month"].min()

    new = xlsx.select(
        "month", "drug", "pack_size", (pl.col("concession_price_gbp") * 100).round(2).alias("concession_pence"),
        pl.col("vmpp").cast(pl.String).str.strip_chars(), pl.lit("code").alias("match_method"),
        pl.lit(None, dtype=pl.String).alias("reason"), pl.lit("cpe_xlsx").alias("source"))

    looks = lookups(xlsx)
    rows = []
    for month, drug, pack_raw, price_raw in html.filter(pl.col("month") < first_coded).rows():
        key = (norm_name(drug), pack_number(pack_raw))
        code, method, reason = None, "unmatched", "no_exact_name_pack_match"
        if key[1] is None:
            reason = "pack_size_unreadable"
        else:
            for variant in name_variants(key[0]):
                for name, d in looks:
                    hit = d.get((variant, key[1]))
                    if hit and len(hit) == 1:
                        code, reason = next(iter(hit)), None
                        method = name if variant == key[0] else name + "_respelled"
                        break
                    if hit:
                        reason = "ambiguous_name_pack"
                if code:
                    break
        pence = price_pence(price_raw)
        rows.append({"month": month, "drug": drug.strip(), "pack_size": key[1], "concession_pence": pence,
                     "vmpp": code, "match_method": method, "reason": reason, "source": "cpe_html",
                     "pack_size_raw": pack_raw})
    old = pl.DataFrame(rows, infer_schema_length=None)
    allc = pl.concat([new.with_columns(pl.col("pack_size").cast(pl.String).alias("pack_size_raw")), old],
                     how="diagonal_relaxed").sort("month", "drug", "pack_size")
    dups = allc.filter(pl.col("vmpp").is_not_null()).group_by("month", "vmpp").len().filter(pl.col("len") > 1).height
    tmp = OUT.with_suffix(".parquet.tmp")
    allc.write_parquet(tmp, compression="zstd")
    tmp.replace(OUT)

    pl.Config.set_tbl_rows(20)
    print("rows", allc.height, "duplicate pack-months", dups, "price missing", allc["concession_pence"].null_count())
    print(allc.group_by(pl.col("month").dt.year().alias("y")).agg(
        pl.len().alias("lines"), pl.col("vmpp").is_not_null().mean().round(4).alias("coded")).sort("y"))
    print(old.group_by("match_method", "reason").len().sort("len", descending=True))
    # reconcile the two CPE publications where both exist
    h = html.filter(pl.col("month") >= first_coded).with_columns(
        pl.col("drug").map_elements(norm_name, return_dtype=pl.String).alias("n"),
        pl.col("pack_size_raw").map_elements(pack_number, return_dtype=pl.Float64).alias("p"))
    x = xlsx.with_columns(pl.col("drug").map_elements(norm_name, return_dtype=pl.String).alias("n"),
                          pl.col("pack_size").alias("p"))
    only_h = h.join(x, on=["month", "n", "p"], how="anti").height
    only_x = x.join(h, on=["month", "n", "p"], how="anti").height
    print("2020+ lines only in html:", only_h, "only in xlsx:", only_x)
    um = old.filter(pl.col("vmpp").is_null()).group_by("drug", "pack_size_raw", "reason").len().sort("len", descending=True)
    um.write_csv(SW / "logs" / "p2_unmatched_concessions.csv")
    print(um.height, "distinct unmatched; lines", um["len"].sum())
    print(um.head(40))


if __name__ == "__main__":
    main()
