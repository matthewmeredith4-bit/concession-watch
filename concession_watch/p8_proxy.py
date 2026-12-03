"""Upgrade run (24 Nov 2026): is a price concession a sign of a shortage? Tested against public supply notices.

Three public yardsticks, none complete:
  1. DHSC official statistics: supply issue notifications per month (all medicines, no product names).
  2. Serious Shortage Protocols (NHSBSA): product-level, dated, but rare (the most severe cases only).
  3. Medicine Supply Notifications as relayed in CPE's public news feed: product-level and dated,
     for the months the feed covers. The full DHSC/SPS list sits behind an NHS login and is not used.

    uv run python -m concession_watch.p8_proxy
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import polars as pl

from . import p8_features as F8
from . import takeda
from .fetch import SW

OUT = SW / "data" / "audit" / "p8_proxy.json"
STAGE = SW / "data" / "stage"
WINDOW = 3   # months either side


def _shift(d: date, k: int) -> date:
    i = d.year * 12 + d.month - 1 + k
    return date(i // 12, i % 12 + 1, 1)


def main():
    p = takeda.publishable(pl.read_parquet(SW / "data" / "panel.parquet")).filter(
        (pl.col("spine_source") == "tariff_file") & (pl.col("month") >= date(2019, 10, 1)) & pl.col("concession_list_published"))
    p = p.sort("vmpp", "month").with_columns(
        pl.col("conceded").shift(1).over("vmpp").fill_null(False).alias("prev"),
        pl.struct("vtm_name", "name").map_elements(lambda s: F8.mol_key(s["vtm_name"], s["name"]), return_dtype=pl.String).alias("mol"))
    p = p.with_columns((pl.col("conceded") & ~pl.col("prev")).alias("onset"))
    last = p["month"].max()
    res: dict = {"panel_months": [str(p["month"].min()), str(last)], "window_months_either_side": WINDOW}

    # ---- 1. aggregate: DHSC supply issue notifications vs concessions, month by month
    f = STAGE / "dhsc_monthly.parquet"
    if f.exists():
        d = pl.read_parquet(f)
        m = p.group_by("month").agg(pl.col("conceded").sum().alias("concessions"), pl.col("onset").sum().alias("new_concessions"))
        j = d.join(m, on="month", how="inner").sort("month")

        def corr(a, b):
            ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
            return round(float(np.corrcoef(a, b)[0, 1]), 2), round(float(np.corrcoef(ra, rb)[0, 1]), 2)

        x = j["supply_issue_notifications"].to_numpy().astype(float)
        agg = {"months": j.height, "from": str(j["month"].min()), "to": str(j["month"].max())}
        for col in ("concessions", "new_concessions"):
            y = j[col].to_numpy().astype(float)
            agg[col] = {"pearson": corr(x, y)[0], "spearman": corr(x, y)[1]}
            lags = {}
            for k in range(-3, 4):   # k > 0: notifications k months BEFORE the concession month
                if k > 0:
                    lags[str(k)] = corr(x[:-k], y[k:])[0]
                elif k < 0:
                    lags[str(k)] = corr(x[-k:], y[:k])[0]
                else:
                    lags["0"] = corr(x, y)[0]
            agg[col]["pearson_by_lead_of_notifications_months"] = lags
        by_year = j.with_columns(pl.col("month").dt.year().alias("year")).group_by("year").agg(
            pl.col("supply_issue_notifications").sum(), pl.col("concessions").sum(), pl.col("new_concessions").sum(),
            pl.len().alias("months")).sort("year")
        agg["by_year"] = by_year.to_dicts()
        agg["monthly"] = [{"m": a.strftime("%Y-%m"), "notif": int(b), "conc": int(c), "new": int(e)} for a, b, c, e in
                          j.select("month", "supply_issue_notifications", "concessions", "new_concessions").rows()]
        res["dhsc_aggregate"] = agg

    # ---- 2 and 3. product level: SSPs and relayed Medicine Supply Notifications, matched on molecule
    ev = F8.load_events().filter(pl.col("kind").is_in(["msn", "ssp"]))
    mols = sorted(set(p["mol"].drop_nulls().to_list()))
    mm = F8.molecule_months(mols, ev, last)
    starts = mm.filter(pl.col("what").is_in(["msn_start", "ssp_start"]))
    res["notices"] = {k: {"n": int(n), "first": str(a), "last": str(b)} for k, n, a, b in
                      ev.group_by("kind").agg(pl.len(), pl.col("start").min().alias("a"), pl.col("start").max().alias("b")).rows()}
    for kind, label in (("msn_start", "medicine_supply_notifications"), ("ssp_start", "serious_shortage_protocols")):
        st = starts.filter(pl.col("what") == kind)
        if not st.height:
            res[label] = {"status": "no dated notices available"}
            continue
        raw = ev.filter(pl.col("kind") == kind[:3])
        lo, hi = F8._first(raw["start"].min()), min(F8._first(raw["start"].max()), last)
        near = pl.concat([st.select("mol", pl.col("month").dt.offset_by(f"{k}mo")) for k in range(-WINDOW, WINDOW + 1)]).unique()
        near = near.with_columns(pl.lit(True).alias("notice_near"))
        cov = p.filter((pl.col("month") >= _shift(lo, WINDOW)) & (pl.col("month") <= _shift(hi, -WINDOW)))
        cov = cov.join(near, on=["mol", "month"], how="left").with_columns(pl.col("notice_near").fill_null(False))
        on, off = cov.filter(pl.col("onset")), cov.filter(~pl.col("conceded"))
        # the other direction: after a notice, does a concession follow for that molecule?
        molm = p.group_by("mol", "month").agg(pl.col("conceded").any().alias("any_conc"), pl.col("onset").any().alias("any_onset"),
                                              (pl.col("category") == "M").any().alias("has_cat_m"))
        fut = pl.concat([molm.select("mol", pl.col("month").dt.offset_by(f"-{k}mo"), "any_conc", "any_onset") for k in range(0, WINDOW + 1)]) \
            .group_by("mol", "month").agg(pl.col("any_conc").any().alias("conc_within_3"), pl.col("any_onset").any().alias("onset_within_3"))
        base = molm.filter((pl.col("month") >= lo) & (pl.col("month") <= _shift(hi, -WINDOW))).join(fut, on=["mol", "month"], how="left")
        noticed = base.join(st.select("mol", "month").unique(), on=["mol", "month"], how="inner")
        res[label] = {
            "feed_months": [str(lo), str(hi)], "notices_matched_to_a_tariff_molecule": int(st["n"].sum()),
            "notices_total": raw.height,
            "molecules_with_a_notice": st["mol"].n_unique(),
            "new_concessions_in_window": on.height,
            "new_concessions_with_notice_within_3_months_pct": round(on["notice_near"].mean() * 100, 1) if on.height else None,
            "comparison_pack_months_not_on_concession": off.height,
            "comparison_with_notice_within_3_months_pct": round(off["notice_near"].mean() * 100, 1) if off.height else None,
            "molecule_months_with_notice": noticed.height,
            "after_notice_concession_within_3_months_pct": round(noticed["conc_within_3"].mean() * 100, 1) if noticed.height else None,
            "after_notice_new_concession_within_3_months_pct": round(noticed["onset_within_3"].mean() * 100, 1) if noticed.height else None,
            "all_molecule_months_concession_within_3_months_pct": round(base["conc_within_3"].mean() * 100, 1),
            "all_molecule_months_new_concession_within_3_months_pct": round(base["onset_within_3"].mean() * 100, 1),
        }
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, indent=1, default=str))
    tmp.replace(OUT)
    print(json.dumps({k: v for k, v in res.items() if k != "dhsc_aggregate"}, indent=1, default=str))
    if "dhsc_aggregate" in res:
        print({k: v for k, v in res["dhsc_aggregate"].items() if k != "monthly"})


if __name__ == "__main__":
    main()
