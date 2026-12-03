"""Phase 5: the live watchlist (upgraded 24 Nov 2026: pack sizes, upgraded model, open part-month check).

Fit the chosen boosted model on every labelled month (target months to the last published
concession list), then score the latest month t whose list is final and whose t+1 Tariff is in
the panel. Nothing here touches the holdout numbers: those stay as scored in Phase 3.

Also reads the concessions already announced for month t+1 on the CPE current-month page (a
part-month list, public), so the watchlist can be compared with what has happened so far.

    uv run python -m concession_watch.p5_watchlist
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

import polars as pl
from bs4 import BeautifulSoup

from . import p3_features as F
from . import p3_model as M
from . import takeda
from .fetch import SW, get

AUDIT = SW / "data" / "audit"
CPE_CURRENT = "https://cpe.org.uk/funding-and-reimbursement/reimbursement/price-concessions/"
SHOW = ["vmpp", "name", "category", "tariff_price_pence", "d_next", "conc_t", "conc_cnt12", "conc_cnt24",
        "months_since_conc", "sib_conc_t", "score"]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def announced_so_far(target: date) -> tuple[list[dict], str]:
    """Concessions listed for the target month on CPE's current page. Returns (rows, status)."""
    try:
        soup = BeautifulSoup(get(CPE_CURRENT, max_age_s=6 * 3600), "lxml")
    except Exception as e:  # blocked or changed: record, do not work around
        return [], f"not_available: {type(e).__name__}"
    label = re.compile(target.strftime("%B %Y"), re.I)
    rows = []
    for table in soup.find_all("table"):
        lab = table.find_previous(string=label)
        if lab is None:
            continue
        for tr in table.find_all("tr"):
            c = [x.get_text(" ", strip=True) for x in tr.find_all(["td", "th"])]
            if len(c) < 3 or not c[0] or c[0].lower().startswith("drug") or not re.search(r"£\s*\d", c[2]):
                continue   # header rows and the page's cookie tables are not concession lines
            rows.append({"drug": c[0], "pack_size_raw": c[1], "price_raw": c[2]})
    seen, out = set(), []
    for r in rows:
        k = (norm(r["drug"]), norm(r["pack_size_raw"]))
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out, ("ok" if out else "no_table_for_target_month")


def pack_label(name: str, size, unit: str | None = None) -> str:
    """Pack name with its pack size, so a price can be read as a price per what."""
    if size is None:
        return name
    n = str(int(size)) if float(size).is_integer() else str(size)
    u = (unit or "").strip().lower()
    return f"{name} ({n}{' ' + u if u in ('ml', 'gram', 'g', 'dose') else ''})"


def size_key(x) -> str:
    """Pack size as a comparable string: 28.0 -> '28', '2.5ml' -> '2.5'."""
    m = re.search(r"\d+(?:\.\d+)?", str(x))
    if not m:
        return ""
    v = float(m.group(0))
    return str(int(v)) if v.is_integer() else str(v)


def match_announced(ann: list[dict], pubp: pl.DataFrame) -> tuple[set, int]:
    key = {(norm(n), size_key(p)): v for n, p, v in zip(pubp["name"], pubp["pack_size"], pubp["vmpp"])}
    hit, unmatched = set(), 0
    for r in ann:
        k = (norm(r["drug"]), size_key(r["pack_size_raw"]))
        if k in key:
            hit.add(key[k])
        else:
            unmatched += 1
    return hit, unmatched


def main():
    from . import p8_features as F8
    f = pl.read_parquet(F8.OUT).filter((pl.col("spine_source") == "tariff_file") & (pl.col("month") >= F.FIRST_REAL_TARIFF))
    labelled = f.filter(pl.col("y_next1").is_not_null() & ~pl.col("takeda_family"))
    t = f.filter(pl.col("y_next1").is_null() & pl.col("in_tariff_next").eq(1))["month"].min()
    assert t is not None and t > labelled["month"].max(), "no unlabelled month with a next-month Tariff"
    live = f.filter(pl.col("month") == t)
    target = date(t.year + (t.month == 12), t.month % 12 + 1, 1)

    chosen = json.loads((AUDIT / "p3_validation.json").read_text())["chosen"]
    v2 = json.loads((AUDIT / "p8_validation.json").read_text())
    cols2 = [c for c in v2["v2_features"] if labelled[c].null_count() < labelled.height]
    y = labelled["y_next1"].cast(pl.Int8).to_numpy()
    g1 = M.gbm(chosen["gbm_params"]).fit(M.X(labelled, F.ALL), y)          # the model as first published (17 Nov)
    g2 = M.gbm(chosen["gbm_params"]).fit(M.X(labelled, cols2), y)          # upgraded model (24 Nov)
    live = live.with_columns(pl.Series("score_v1", g1.predict_proba(M.X(live, F.ALL))[:, 1]),
                             pl.Series("score", g2.predict_proba(M.X(live, cols2))[:, 1]))
    pack = pl.read_parquet(SW / "data" / "stage" / "pack_dim.parquet").select("vmpp", "pack_size", "unit")
    pub = takeda.publishable(live).filter(pl.col("in_tariff_next") == 1).join(pack, on="vmpp", how="left")
    pub = pub.with_columns(pl.struct("name", "pack_size", "unit").map_elements(
        lambda r: pack_label(r["name"], r["pack_size"], r["unit"]), return_dtype=pl.String).alias("label"),
        (pl.col("tariff_price_pence") * pl.col("d_next").exp()).round(0).alias("tariff_next_pence"))

    new = pub.filter(pl.col("conc_t") == 0).sort("score", descending=True)
    on = pub.filter(pl.col("conc_t") == 1).sort("score", descending=True)

    # how the CPE list for month t maps to the packs shown (QA 18 Nov: 240 here against CPE's 245 lines)
    conc = pl.read_parquet(SW / "data" / "stage" / "concessions.parquet").filter(pl.col("month") == t)
    allt = live.filter(pl.col("conc_t") == 1)
    lines = {"cpe_lines": conc.height, "matched_to_tariff_pack": allt.height,
             "excluded_takeda_family": int(allt["takeda_family"].sum()), "shown": on.height}

    # part-month check against what CPE has announced for the target month so far
    ann, status = announced_so_far(target)
    hit_vmpp, unmatched = match_announced(ann, pub)
    checked = status == "ok"
    show = SHOW + ["label", "pack_size", "tariff_next_pence", "gap_next_lastconc", "priced_in", "score_v1"]

    def rows(df, n, by="score"):
        d = df.sort(by, descending=True).head(n).select(show).with_columns(
            pl.col("score").round(4), pl.col("score_v1").round(4), pl.col("d_next").round(4), pl.col("gap_next_lastconc").round(4))
        out = d.to_dicts()
        for i, r in enumerate(out, 1):
            r["rank"] = i
            r["announced_so_far"] = (r["vmpp"] in hit_vmpp) if checked else None
        return out

    top20, top50 = rows(new, 20), rows(new, 50)
    v1_top50 = rows(new, 50, "score_v1")
    new_ann = new.filter(pl.col("vmpp").is_in(list(hit_vmpp)))
    # the list as published on 17 Nov, checked as it stood (frozen file), not as refitted today
    frozen_f = AUDIT / f"p5_watchlist_{target.strftime('%Y-%m')}_v1_frozen.json"
    frozen = None
    if frozen_f.exists():
        fz = json.loads(frozen_f.read_text())
        f50 = [r["vmpp"] for r in fz["top50_new"]]
        meta = {r["vmpp"]: r for r in new.select("vmpp", "months_since_conc", "priced_in", "gap_next_lastconc", "label").to_dicts()}
        frozen = {
            "published": fz["as_of"], "same_top20_when_refitted_today": [r["vmpp"] for r in v1_top50[:20]] == f50[:20],
            "expected_hits_top20": round(sum(r["score"] for r in fz["top20_new"]), 1),
            "expected_hits_top50": round(sum(r["score"] for r in fz["top50_new"]), 1),
            "top20_announced": sum(v in hit_vmpp for v in f50[:20]) if checked else None,
            "top50_announced": sum(v in hit_vmpp for v in f50) if checked else None,
            "top50_announced_labels": [meta[v]["label"] for v in f50 if v in hit_vmpp and v in meta] if checked else None,
            "top50_came_off_concession_last_month": sum(1 for v in f50 if v in meta and meta[v]["months_since_conc"] == 1),
            "top50_tariff_now_at_or_above_last_concession_price": sum(1 for v in f50 if v in meta and meta[v]["priced_in"] == 1),
            "top50_still_in_upgraded_top50": len(set(f50) & {r["vmpp"] for r in top50}),
        }
    # where did the announced NEW concessions sit in each ranking?
    rk = new.with_columns(pl.col("score").rank("ordinal", descending=True).alias("rk2"),
                          pl.col("score_v1").rank("ordinal", descending=True).alias("rk1")).filter(pl.col("vmpp").is_in(list(hit_vmpp)))
    res = {
        "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "feature_month": str(t), "target_month": str(target), "model": "upgraded (24 Nov 2026)",
        "upgraded_groups": v2["kept_groups"], "n_features": len(cols2),
        "fit_rows": labelled.height, "fit_feature_months": [str(labelled["month"].min()), str(labelled["month"].max())],
        "packs_scored": pub.height, "on_concession_now": on.height, "not_on_concession_now": new.height,
        "concession_lines_feature_month": lines,
        "expected_concessions_next_month": round(float(pub["score"].sum()), 1),
        "expected_rollovers": round(float(on["score"].sum()), 1),
        "expected_new": round(float(new["score"].sum()), 1),
        "expected_hits_top20": round(sum(r["score"] for r in top20), 1),
        "expected_hits_top50": round(sum(r["score"] for r in top50), 1),
        "rollover_score_over_half": int((on["score"] > 0.5).sum()),
        "v1_expected": {"all": round(float(pub["score_v1"].sum()), 1), "rollovers": round(float(on["score_v1"].sum()), 1),
                        "new": round(float(new["score_v1"].sum()), 1)},
        "top20_new": top20, "top50_new": top50,
        "part_month_check": {
            "source": CPE_CURRENT, "status": status, "read_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "lines_announced": len(ann),
            "matched_to_scored_pack": len(hit_vmpp), "unmatched_or_excluded": unmatched,
            "announced_already_on_concession": int(on.filter(pl.col("vmpp").is_in(list(hit_vmpp))).height),
            "on_concession_last_month_not_yet_announced": int(on.filter(~pl.col("vmpp").is_in(list(hit_vmpp))).height),
            "announced_new": new_ann.height,
            "top20_new_announced": sum(bool(r["announced_so_far"]) for r in top20) if checked else None,
            "top50_new_announced": sum(bool(r["announced_so_far"]) for r in top50) if checked else None,
            "new_base_rate_so_far": round(new_ann.height / new.height, 4) if checked and new.height else None,
            "announced_new_median_rank_upgraded": float(rk["rk2"].median()) if rk.height else None,
            "announced_new_median_rank_v1": float(rk["rk1"].median()) if rk.height else None,
            "announced_new_in_top200_upgraded": int((rk["rk2"] <= 200).sum()) if rk.height else None,
            "announced_new_in_top200_v1": int((rk["rk1"] <= 200).sum()) if rk.height else None,
            "announced_new_labels": new_ann.sort("score", descending=True)["label"].to_list() if checked else None,
            "announced_new_never_conceded_before": int(new_ann["months_since_conc"].is_null().sum()) if checked else None,
            "announced_new_by_category": {k: v for k, v in new_ann.group_by("category").len().rows()} if checked else None,
            "note": "part-month list: more concessions are normally added until the month closes",
        },
        "v1_list_as_published": frozen,
    }
    takeda.assert_no_leak([r["name"] for r in top50] + on["name"].to_list() + (res["part_month_check"]["announced_new_labels"] or []))
    out = AUDIT / "p5_watchlist.json"
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, indent=1, default=str))
    tmp.replace(out)
    print({k: v for k, v in res.items() if k not in ("top20_new", "top50_new")})
    for r in top20:
        print(r["rank"], r["label"], r["category"], r["tariff_price_pence"], r["d_next"], r["conc_cnt12"],
              r["months_since_conc"], r["priced_in"], r["score"], r["score_v1"], r["announced_so_far"])


if __name__ == "__main__":
    main()
