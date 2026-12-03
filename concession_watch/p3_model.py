"""Phase 3: baselines, models and back-test.

  python -m concession_watch.p3_model validate   # fit on train, compare on validation, save choices
  python -m concession_watch.p3_model holdout    # ONCE: refit on train+validation, score 2025-2026

Split by the month being predicted (t+1): train to Dec 2022, validation 2023-2024, holdout
2025 onwards. Takeda-family packs are left out of fitting and scoring altogether.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import p3_features as F
from .fetch import SW

AUDIT = SW / "data" / "audit"
TRAIN_END, VALID_END = date(2022, 12, 1), date(2024, 12, 1)   # last predicted month of each block
SEED = 20261116


def load(real_tariff_only: bool = True) -> pl.DataFrame:
    f = pl.read_parquet(F.OUT).filter(~pl.col("takeda_family") & pl.col("y_next1").is_not_null())
    if real_tariff_only:
        f = f.filter((pl.col("spine_source") == "tariff_file") & (pl.col("month") >= F.FIRST_REAL_TARIFF))
    return f.with_columns(pl.col("month").dt.offset_by("1mo").alias("target_month"),
                          pl.col("y_next1").cast(pl.Int8), pl.col("y_next3").cast(pl.Int8))


def strict(f: pl.DataFrame) -> pl.DataFrame:
    """Concession history as known one month earlier (through t-1 instead of t)."""
    prev = f.select("vmpp", pl.col("month").dt.offset_by("1mo"), *[pl.col(c).alias(c + "_p") for c in F.HISTORY])
    g = f.join(prev, on=["vmpp", "month"], how="left")
    return g.with_columns([pl.col(c + "_p").alias(c) for c in F.HISTORY]).drop([c + "_p" for c in F.HISTORY])


def blocks(f: pl.DataFrame):
    tr = f.filter(pl.col("target_month") <= TRAIN_END)
    va = f.filter((pl.col("target_month") > TRAIN_END) & (pl.col("target_month") <= VALID_END))
    ho = f.filter(pl.col("target_month") > VALID_END)
    return tr, va, ho


def X(df: pl.DataFrame, cols) -> np.ndarray:
    return df.select([pl.col(c).cast(pl.Float64) for c in cols]).to_numpy()


def gbm(params: dict) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(random_state=SEED, early_stopping=False, **params)


def logit(C: float):
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                         LogisticRegression(C=C, max_iter=2000))


# ---- metrics -------------------------------------------------------------------------------
def precision_at_k(y: np.ndarray, s: np.ndarray, k: int) -> float:
    """Expected precision in the top k when ties are broken at random."""
    if len(y) == 0:
        return float("nan")
    k = min(k, len(y))
    order = np.argsort(-s, kind="stable")
    y, s = y[order], s[order]
    cut = s[k - 1]
    above = s > cut
    tied = s == cut
    take = k - above.sum()
    return float((y[above].sum() + take * y[tied].mean()) / k)


def monthly(df: pl.DataFrame, score: np.ndarray, target: str = "y_next1") -> dict:
    d = df.select("target_month", target, "conc_t").with_columns(pl.Series("s", score))
    out = {"p20": [], "p50": [], "onset_p20": [], "onset_p50": [], "positives": [], "onsets": []}
    for _, g in d.group_by("target_month", maintain_order=True):
        y, s, c = g[target].to_numpy(), g["s"].to_numpy(), g["conc_t"].to_numpy()
        out["p20"].append(precision_at_k(y, s, 20))
        out["p50"].append(precision_at_k(y, s, 50))
        new = c == 0
        out["onset_p20"].append(precision_at_k(y[new], s[new], 20))
        out["onset_p50"].append(precision_at_k(y[new], s[new], 50))
        out["positives"].append(int(y.sum()))
        out["onsets"].append(int(y[new].sum()))
    y, c = d[target].to_numpy(), d["conc_t"].to_numpy()
    new = c == 0
    res = {k: round(float(np.mean(v)), 4) for k, v in out.items()}
    res.update(months=len(out["p20"]), rows=len(y), base_rate=round(float(y.mean()), 4),
               auc_pr=round(float(average_precision_score(y, score)), 4),
               auc_roc=round(float(roc_auc_score(y, score)), 4),
               onset_base_rate=round(float(y[new].mean()), 4),
               onset_auc_pr=round(float(average_precision_score(y[new], score[new])), 4),
               onset_auc_roc=round(float(roc_auc_score(y[new], score[new])), 4))
    return res


def calibration(y: np.ndarray, p: np.ndarray) -> dict:
    edges = [0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0001]
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        if m.sum():
            rows.append({"bin": f"{lo:.2f}-{min(hi, 1):.2f}", "n": int(m.sum()), "mean_predicted": round(float(p[m].mean()), 4),
                         "observed": round(float(y[m].mean()), 4)})
    return {"brier": round(float(brier_score_loss(y, p)), 5), "bins": rows}


def lead_time(df: pl.DataFrame, score: np.ndarray, k: int = 50) -> dict:
    """For each new concession (not conceded in t, conceded in t+1): for how many consecutive months up to t
    was the pack in that month's top-k list of not-yet-conceded packs?"""
    d = df.select("vmpp", "month", "target_month", "y_next1", "conc_t").with_columns(pl.Series("s", score))
    d = d.with_columns(pl.when(pl.col("conc_t") == 0).then(pl.col("s")).rank("ordinal", descending=True)
                       .over("month").alias("rk"))
    d = d.with_columns(((pl.col("conc_t") == 0) & (pl.col("rk") <= k)).alias("flag"))
    flags = {(v, m): fl for v, m, fl in d.select("vmpp", "month", "flag").rows()}
    first = d["month"].min()
    leads = []
    for v, m in d.filter((pl.col("y_next1") == 1) & (pl.col("conc_t") == 0)).select("vmpp", "month").rows():
        n, cur = 0, m
        while flags.get((v, cur)):
            n += 1
            cur = date(cur.year - (cur.month == 1), (cur.month - 2) % 12 + 1, 1)
        leads.append(n)
    a = np.array(leads)
    return {"k": k, "new_concessions": int(len(a)), "flagged_month_before": round(float((a >= 1).mean()), 4),
            "flagged_2_months_running": round(float((a >= 2).mean()), 4),
            "flagged_3_months_running": round(float((a >= 3).mean()), 4)}


BASELINES = {
    "persistence (conceded this month)": lambda d: d["conc_t"].to_numpy().astype(float),
    "any concession in last 12 months": lambda d: (d["conc_cnt12"].to_numpy() > 0).astype(float),
    "count of concessions in last 12 months": lambda d: d["conc_t"].to_numpy() * 100.0 + d["conc_cnt12"].to_numpy(),
}
GBM_GRID = [
    {"max_iter": 200, "learning_rate": 0.05, "max_leaf_nodes": 15, "min_samples_leaf": 50, "l2_regularization": 1.0},
    {"max_iter": 400, "learning_rate": 0.03, "max_leaf_nodes": 31, "min_samples_leaf": 100, "l2_regularization": 1.0},
    {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 7, "min_samples_leaf": 200, "l2_regularization": 5.0},
]
LOGIT_GRID = [0.01, 0.1, 1.0]


def validate():
    f = load()
    tr, va, _ = blocks(f)
    res: dict = {"split": {"train_rows": tr.height, "valid_rows": va.height,
                           "train_months": [str(tr["target_month"].min()), str(tr["target_month"].max())],
                           "valid_months": [str(va["target_month"].min()), str(va["target_month"].max())]},
                 "baselines": {}, "gbm": [], "logit": []}
    for name, fn in BASELINES.items():
        res["baselines"][name] = monthly(va, fn(va))
    ytr = tr["y_next1"].to_numpy()
    best = {}
    for C in LOGIT_GRID:
        m = logit(C).fit(X(tr, F.ALL), ytr)
        r = monthly(va, m.predict_proba(X(va, F.ALL))[:, 1])
        res["logit"].append({"C": C, **r})
        if "logit" not in best or r["auc_pr"] > best["logit"][1]["auc_pr"]:
            best["logit"] = (C, r)
    for params in GBM_GRID:
        m = gbm(params).fit(X(tr, F.ALL), ytr)
        s = m.predict_proba(X(va, F.ALL))[:, 1]
        r = monthly(va, s)
        res["gbm"].append({"params": params, **r})
        if "gbm" not in best or r["auc_pr"] > best["gbm"][1]["auc_pr"]:
            best["gbm"] = (params, r, s, m)
    res["chosen"] = {"logit_C": best["logit"][0], "gbm_params": best["gbm"][0]}
    params, _, s, model = best["gbm"]
    res["gbm_calibration_valid"] = calibration(va["y_next1"].to_numpy(), s)
    res["gbm_lead_time_valid"] = lead_time(va, s)

    # which feature groups matter (validation, chosen GBM settings)
    groups = {"history only": F.HISTORY + F.SEASON, "history + tariff": F.HISTORY + F.TARIFF + F.SEASON,
              "tariff + volume (no concession history)": F.TARIFF + F.VOLUME + F.SEASON}
    res["ablation"] = {}
    for name, cols in groups.items():
        m = gbm(params).fit(X(tr, cols), ytr)
        res["ablation"][name] = monthly(va, m.predict_proba(X(va, cols))[:, 1])
    # strict timing: concession history only through t-1
    fs = strict(f)
    trs, vas, _ = blocks(fs)
    cols = [c for c in F.ALL if c not in F.STRICT_DROP]
    m = gbm(params).fit(X(trs, cols), trs["y_next1"].to_numpy())
    res["strict_gbm"] = monthly(va, m.predict_proba(X(vas, cols))[:, 1])
    res["strict_persistence"] = monthly(va, vas["conc_l1"].fill_null(0).to_numpy().astype(float))
    # does training on the reconstructed 2014-2019 rows help? (history + season only: no real Tariff then)
    allf = load(real_tariff_only=False)
    tr_all = allf.filter(pl.col("target_month") <= TRAIN_END)
    cols = F.HISTORY + F.SEASON
    m = gbm(params).fit(X(tr_all, cols), tr_all["y_next1"].to_numpy())
    res["history_only_trained_from_2014"] = {"train_rows": tr_all.height, **monthly(va, m.predict_proba(X(va, cols))[:, 1])}
    # secondary target: concession within three months
    y3tr, va3 = tr.filter(pl.col("y_next3").is_not_null()), va.filter(pl.col("y_next3").is_not_null())
    m3 = gbm(params).fit(X(y3tr, F.ALL), y3tr["y_next3"].to_numpy())
    res["gbm_next3_valid"] = monthly(va3, m3.predict_proba(X(va3, F.ALL))[:, 1], "y_next3")
    res["persistence_next3_valid"] = monthly(va3, va3["conc_t"].to_numpy().astype(float), "y_next3")
    # permutation importance on validation (drop in onset AUC-PR), top features
    rng = np.random.default_rng(SEED)
    Xv, yv, new = X(va, F.ALL), va["y_next1"].to_numpy(), va["conc_t"].to_numpy() == 0
    base_all, base_new = average_precision_score(yv, s), average_precision_score(yv[new], s[new])
    imp = []
    for j, c in enumerate(F.ALL):
        Xp = Xv.copy()
        Xp[:, j] = rng.permutation(Xp[:, j])
        sp = model.predict_proba(Xp)[:, 1]
        imp.append({"feature": c, "drop_auc_pr": round(float(base_all - average_precision_score(yv, sp)), 4),
                    "drop_onset_auc_pr": round(float(base_new - average_precision_score(yv[new], sp[new])), 4)})
    res["permutation_importance"] = sorted(imp, key=lambda r: -r["drop_onset_auc_pr"])
    (AUDIT / "p3_validation.json").write_text(json.dumps(res, indent=1))
    show = {"baselines": res["baselines"], "logit": res["logit"], "gbm": [{k: v for k, v in g.items() if k != "params"} for g in res["gbm"]]}
    for grp, items in show.items():
        for it in (items.items() if isinstance(items, dict) else enumerate(items)):
            r = it[1]
            print(grp, str(it[0])[:38], {k: r[k] for k in ("auc_pr", "p20", "p50", "onset_auc_pr", "onset_p20", "onset_p50")})
    for k in ("strict_gbm", "strict_persistence", "history_only_trained_from_2014", "gbm_next3_valid", "persistence_next3_valid"):
        print(k, {a: res[k][a] for a in ("auc_pr", "p20", "p50", "onset_auc_pr", "onset_p20", "onset_p50")})
    for k, r in res["ablation"].items():
        print("ablation", k, {a: r[a] for a in ("auc_pr", "p20", "p50", "onset_auc_pr", "onset_p20", "onset_p50")})
    print(res["gbm_lead_time_valid"], res["gbm_calibration_valid"]["brier"])
    print([(r["feature"], r["drop_onset_auc_pr"]) for r in res["permutation_importance"][:10]])


def holdout():
    out = AUDIT / "p3_holdout.json"
    if out.exists():
        sys.exit("holdout already scored once; refusing to score it again")
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "concession_watch", "data/panel.parquet"],
                           capture_output=True, text=True, cwd=SW).stdout.strip()
    if dirty:
        sys.exit("commit code and data before scoring the holdout:\n" + dirty)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=SW).stdout.strip()
    chosen = json.loads((AUDIT / "p3_validation.json").read_text())["chosen"]
    f = load()
    tr, va, ho = blocks(f)
    fit = pl.concat([tr, va])
    res = {"commit_before_scoring": commit, "fit_rows": fit.height, "holdout_rows": ho.height,
           "holdout_months": [str(ho["target_month"].min()), str(ho["target_month"].max())], "chosen": chosen,
           "baselines": {n: monthly(ho, fn(ho)) for n, fn in BASELINES.items()}}
    g = gbm(chosen["gbm_params"]).fit(X(fit, F.ALL), fit["y_next1"].to_numpy())
    s = g.predict_proba(X(ho, F.ALL))[:, 1]
    res["gbm"] = monthly(ho, s)
    res["gbm_calibration"] = calibration(ho["y_next1"].to_numpy(), s)
    res["gbm_lead_time"] = lead_time(ho, s)
    lg = logit(chosen["logit_C"]).fit(X(fit, F.ALL), fit["y_next1"].to_numpy())
    res["logit"] = monthly(ho, lg.predict_proba(X(ho, F.ALL))[:, 1])
    by_year = {}
    for y in sorted(set(ho["target_month"].dt.year())):
        m = (ho["target_month"].dt.year() == y).to_numpy()
        by_year[str(y)] = {"gbm": monthly(ho.filter(pl.Series(m)), s[m]),
                           "persistence": monthly(ho.filter(pl.Series(m)), ho.filter(pl.Series(m))["conc_t"].to_numpy().astype(float))}
    res["by_year"] = by_year
    ho3 = ho.filter(pl.col("y_next3").is_not_null())
    fit3 = fit.filter(pl.col("y_next3").is_not_null())
    g3 = gbm(chosen["gbm_params"]).fit(X(fit3, F.ALL), fit3["y_next3"].to_numpy())
    res["gbm_next3"] = monthly(ho3, g3.predict_proba(X(ho3, F.ALL))[:, 1], "y_next3")
    res["persistence_next3"] = monthly(ho3, ho3["conc_t"].to_numpy().astype(float), "y_next3")
    # where it fails: the biggest misses and false alarms among packs not conceded in month t
    d = ho.select("month", "target_month", "name", "category", "conc_t", "y_next1", "d_next", "conc_cnt12").with_columns(pl.Series("score", s))
    new = d.filter(pl.col("conc_t") == 0)
    res["missed_new_concessions_lowest_scores"] = new.filter(pl.col("y_next1") == 1).sort("score").head(15).with_columns(
        pl.col("month").cast(pl.String), pl.col("target_month").cast(pl.String)).to_dicts()
    res["false_alarms_highest_scores"] = new.filter(pl.col("y_next1") == 0).sort("score", descending=True).head(15).with_columns(
        pl.col("month").cast(pl.String), pl.col("target_month").cast(pl.String)).to_dicts()
    cat = {}
    for c in ("A", "C", "M"):
        m = (ho["category"] == c).to_numpy()
        cat[c] = monthly(ho.filter(pl.Series(m)), s[m])
    res["gbm_by_category"] = cat
    ho.select("month", "vmpp", "y_next1", "conc_t").with_columns(pl.Series("score", s)).write_parquet(
        SW / "data" / "stage" / "holdout_scores.parquet", compression="zstd")
    out.write_text(json.dumps(res, indent=1))
    for k in ("gbm", "logit"):
        print(k, {a: res[k][a] for a in ("auc_pr", "p20", "p50", "onset_auc_pr", "onset_p20", "onset_p50", "base_rate", "onset_base_rate")})
    for k, r in res["baselines"].items():
        print(k[:30], {a: r[a] for a in ("auc_pr", "p20", "p50", "onset_auc_pr", "onset_p20", "onset_p50")})
    print(res["gbm_lead_time"], commit)


if __name__ == "__main__":
    {"validate": validate, "holdout": holdout}[sys.argv[1]]()
