"""Phase 4: re-express the once-scored holdout without packs flagged Takeda-family after scoring.

No refit and no new scoring: the saved scores are filtered and the same metric code is applied.
Run: python -m concession_watch.p4_fixes
"""
import json

import polars as pl

from . import takeda
from .fetch import SW
from .p3_model import calibration, lead_time, monthly


def main():
    s = pl.read_parquet(SW / "data" / "stage" / "holdout_scores.parquet")
    bad = takeda.flagged_vmpps()
    keep = s.filter(~pl.col("vmpp").is_in(list(bad))).with_columns(
        pl.col("month").dt.offset_by("1mo").alias("target_month"))
    keep.drop("target_month").write_parquet(SW / "data" / "stage" / "holdout_scores_published.parquet", compression="zstd")
    res = {"rows_scored": s.height, "rows_kept": keep.height,
           "packs_removed": s["vmpp"].n_unique() - keep["vmpp"].n_unique(),
           "gbm": monthly(keep, keep["score"].to_numpy()),
           "persistence": monthly(keep, keep["conc_t"].to_numpy().astype(float)),
           # same published rows for every figure shown (QA 18 Nov: the calibration table used the 77,908 scored rows)
           "gbm_calibration": calibration(keep["y_next1"].cast(pl.Int8).to_numpy(), keep["score"].to_numpy()),
           "gbm_lead_time": lead_time(keep, keep["score"].to_numpy())}
    (SW / "data" / "audit" / "p4_holdout_after_extra_exclusions.json").write_text(json.dumps(res, indent=1))
    print(res["rows_scored"], res["rows_kept"], res["packs_removed"], {k: res["gbm"][k] for k in ("auc_pr", "p20", "p50", "onset_p20", "onset_p50")})


if __name__ == "__main__":
    main()
