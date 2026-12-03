"""Upgrade run (24 Nov 2026): which extra warning signs add value, and one holdout score for the upgraded model.

  python -m concession_watch.p8_model validate   # fit on train (to Dec 2022), compare on validation (2023-2024)
  python -m concession_watch.p8_model holdout    # ONCE: refit on train+validation, score Jan 2025 - Oct 2026

Rules kept from Phase 3: same split, same boosted settings (chosen on validation in Phase 3 and
not re-tuned here), same metric code, Takeda-family packs out of fitting and scoring. A feature
group joins the upgraded model only if (1) it is point-in-time, not a present-day snapshot, and
(2) it raises new-concession AUC-PR on VALIDATION and stays positive in at least 90% of month resamples.
The holdout is touched by `holdout` only, which records the commit and refuses to run twice.
"""
from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import polars as pl

from . import p3_features as F
from . import p3_model as M
from . import p8_features as F8
from . import takeda
from .fetch import SW

AUDIT = SW / "data" / "audit"
KEYS = ("auc_pr", "p20", "p50", "onset_auc_pr", "onset_p20", "onset_p50")
GROUPS = {"gap": F8.GAP, "season": F8.SEASON2, "ssp": F8.SSP_F, "relayed_supply_notices": F8.NEWS_F,
          "suppliers_snapshot": F8.SUPPLIERS, "intl_shortage_lists_snapshot": F8.INTL}
POINT_IN_TIME = ("gap", "season", "ssp", "relayed_supply_notices")


def load() -> pl.DataFrame:
    f = pl.read_parquet(F8.OUT).filter(~pl.col("takeda_family") & pl.col("y_next1").is_not_null()
                                       & (pl.col("spine_source") == "tariff_file") & (pl.col("month") >= F.FIRST_REAL_TARIFF))
    return f.with_columns(pl.col("month").dt.offset_by("1mo").alias("target_month"),
                          pl.col("y_next1").cast(pl.Int8), pl.col("y_next3").cast(pl.Int8))


def fit_score(tr, te, cols, params):
    """One fit (the boosted model has no random element with these settings) and its scores."""
    cols = [c for c in cols if tr[c].null_count() < tr.height]   # a signal with no history in the fit window cannot be learned
    g = M.gbm(params).fit(M.X(tr, cols), tr["y_next1"].to_numpy())
    return g.predict_proba(M.X(te, cols))[:, 1], cols


def month_bootstrap(te: pl.DataFrame, s_base: np.ndarray, s_new: np.ndarray, n: int = 500) -> dict:
    """How sure is the gain? Resample whole months with replacement and recompute the difference in
    new-concession AUC-PR each time (paired: both models see the same resampled months)."""
    from sklearn.metrics import average_precision_score as ap
    d = te.select("target_month", "y_next1", "conc_t").with_columns(pl.Series("a", s_base), pl.Series("b", s_new)).filter(pl.col("conc_t") == 0)
    parts = [g for _, g in d.group_by("target_month", maintain_order=True)]
    rng = np.random.default_rng(M.SEED)
    diffs = []
    for _ in range(n):
        pick = pl.concat([parts[i] for i in rng.integers(0, len(parts), len(parts))])
        y = pick["y_next1"].to_numpy()
        diffs.append(ap(y, pick["b"].to_numpy()) - ap(y, pick["a"].to_numpy()))
    diffs = np.array(diffs)
    return {"resamples": n, "share_positive": round(float((diffs > 0).mean()), 3),
            "p05": round(float(np.quantile(diffs, 0.05)), 4), "p50": round(float(np.median(diffs)), 4),
            "p95": round(float(np.quantile(diffs, 0.95)), 4)}


def validate():
    f = load()
    tr, va, _ = M.blocks(f)
    params = json.loads((AUDIT / "p3_validation.json").read_text())["chosen"]["gbm_params"]
    res = {"params": params, "rows": {"train": tr.height, "valid": va.height}, "configs": {}}
    scores = {}

    def run(name, cols):
        s, used = fit_score(tr, va, cols, params)
        m = M.monthly(va, s)
        scores[name] = s
        res["configs"][name] = {"n_features": len(used), "dropped_no_history": sorted(set(cols) - set(used)), **{k: m[k] for k in KEYS}}
        print(f"{name:46} {len(used):3} ", {k: m[k] for k in KEYS}, flush=True)
        return m

    BASE = "base (42 features, as Phase 3)"
    base = run(BASE, F.ALL)
    noseason = run("base without month-of-year", [c for c in F.ALL if c not in F.SEASON])
    res["month_of_year_already_in_base"] = {"gain_onset_auc_pr": round(base["onset_auc_pr"] - noseason["onset_auc_pr"], 4),
                                            "bootstrap": month_bootstrap(va, scores["base without month-of-year"], scores[BASE])}
    gains = {}
    for g, cols in GROUPS.items():
        if all(tr[c].null_count() == tr.height for c in cols):
            gains[g] = {"not_testable": "no data for this signal in the training years", "point_in_time": g in POINT_IN_TIME}
            print("base + " + g, "not testable: no history before the validation years", flush=True)
            continue
        m = run("base + " + g, F.ALL + cols)
        gains[g] = {"gain_onset_auc_pr": round(m["onset_auc_pr"] - base["onset_auc_pr"], 4),
                    "gain_onset_p20": round(m["onset_p20"] - base["onset_p20"], 4),
                    "gain_auc_pr_all": round(m["auc_pr"] - base["auc_pr"], 4),
                    "bootstrap": month_bootstrap(va, scores[BASE], scores["base + " + g]),
                    "point_in_time": g in POINT_IN_TIME}
        print("   ", gains[g], flush=True)
    keep = [g for g in POINT_IN_TIME if gains[g].get("gain_onset_auc_pr", 0) > 0 and gains[g]["bootstrap"]["share_positive"] >= 0.9]
    res["gains_vs_base"] = gains
    res["rule"] = ("keep a point-in-time group if it raises new-concession AUC-PR on validation and the gain is positive in at "
                   "least 90% of 500 resamples of the 24 validation months")
    res["kept_groups"] = keep
    v2 = F.ALL + [c for g in keep for c in GROUPS[g]]
    res["v2_features"] = v2
    if keep:
        m = run("upgraded = base + " + " + ".join(keep), v2)
        res["upgraded_vs_base"] = {"gain_onset_auc_pr": round(m["onset_auc_pr"] - base["onset_auc_pr"], 4),
                                   "bootstrap": month_bootstrap(va, scores[BASE], scores["upgraded = base + " + " + ".join(keep)])}
    run("everything incl. snapshots (not eligible)", F.ALL + [c for g in GROUPS.values() for c in g])
    # the gap in one table: packs that came off concession last month, by whether the new Tariff price covers the old concession price
    off = pl.concat([tr, va]).filter((pl.col("conc_t") == 0) & (pl.col("months_since_conc") == 1))
    res["just_off_concession_train_valid"] = (
        off.group_by("priced_in").agg(pl.len().alias("pack_months"), (pl.col("y_next1").mean() * 100).round(1).alias("back_on_next_month_pct"))
        .sort("priced_in").to_dicts())
    (AUDIT / "p8_validation.json").write_text(json.dumps(res, indent=1))
    print("kept", keep)
    print(res["just_off_concession_train_valid"])


def holdout():
    out = AUDIT / "p8_holdout.json"
    if out.exists():
        sys.exit("upgraded model: holdout already scored once; refusing to score it again")
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "concession_watch", "data/panel.parquet",
                            "data/stage", "data/audit/p8_validation.json"],
                           capture_output=True, text=True, cwd=SW).stdout.strip()
    if dirty:
        sys.exit("commit code, staged data and the validation choices before scoring the holdout:\n" + dirty)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=SW).stdout.strip()
    val = json.loads((AUDIT / "p8_validation.json").read_text())
    params, v2 = val["params"], val["v2_features"]
    f = load()
    tr, va, ho = M.blocks(f)
    fit = pl.concat([tr, va])
    pub = pl.read_parquet(SW / "data" / "stage" / "holdout_scores_published.parquet").select("month", "vmpp")
    ho = ho.join(pub, on=["month", "vmpp"], how="inner").sort("month", "vmpp")   # the same 77,305 published rows as v1
    res = {"commit_before_scoring": commit, "fit_rows": fit.height, "holdout_rows": ho.height,
           "holdout_months": [str(ho["target_month"].min()), str(ho["target_month"].max())],
           "kept_groups": val["kept_groups"], "n_features": len(v2)}
    s2, _ = fit_score(fit, ho, v2, params)
    s1, _ = fit_score(fit, ho, F.ALL, params)   # base features refitted on exactly the same rows: like-for-like
    res["upgraded"] = M.monthly(ho, s2)
    res["base_refit"] = M.monthly(ho, s1)
    res["paired_month_bootstrap_onset_auc_pr"] = month_bootstrap(ho, s1, s2)
    res["baselines"] = {n: M.monthly(ho, fn(ho)) for n, fn in M.BASELINES.items()}
    res["upgraded_calibration"] = M.calibration(ho["y_next1"].to_numpy(), s2)
    res["upgraded_lead_time"] = M.lead_time(ho, s2)
    res["base_lead_time_refit"] = M.lead_time(ho, s1)
    by_year = {}
    for y in sorted(set(ho["target_month"].dt.year())):
        m = (ho["target_month"].dt.year() == y).to_numpy()
        by_year[str(y)] = {"upgraded": M.monthly(ho.filter(pl.Series(m)), s2[m]), "base": M.monthly(ho.filter(pl.Series(m)), s1[m])}
    res["by_year"] = by_year
    # paired month-by-month difference in top-20 hits among packs not yet conceded
    d = ho.select("target_month", "y_next1", "conc_t").with_columns(pl.Series("s1", s1), pl.Series("s2", s2)).filter(pl.col("conc_t") == 0)
    rows = []
    for (tm,), g in d.group_by("target_month", maintain_order=True):
        rows.append({"target": tm.strftime("%Y-%m"), "new": int(g["y_next1"].sum()),
                     "hits20_base": int(g.sort("s1", descending=True).head(20)["y_next1"].sum()),
                     "hits20_upgraded": int(g.sort("s2", descending=True).head(20)["y_next1"].sum()),
                     "hits50_base": int(g.sort("s1", descending=True).head(50)["y_next1"].sum()),
                     "hits50_upgraded": int(g.sort("s2", descending=True).head(50)["y_next1"].sum())})
    res["monthly_new_only"] = sorted(rows, key=lambda r: r["target"])
    ho.select("month", "vmpp", "y_next1", "conc_t").with_columns(pl.Series("score", s2), pl.Series("score_base", s1)).write_parquet(
        SW / "data" / "stage" / "holdout_scores_v2.parquet", compression="zstd")
    out.write_text(json.dumps(res, indent=1))
    for k in ("base_refit", "upgraded"):
        print(k, {a: res[k][a] for a in KEYS})
    print(res["paired_month_bootstrap_onset_auc_pr"])
    print(res["upgraded_lead_time"], commit)


if __name__ == "__main__":
    {"validate": validate, "holdout": holdout}[sys.argv[1]]()
