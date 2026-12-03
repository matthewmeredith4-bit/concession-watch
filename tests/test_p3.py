"""Look-ahead guards for the Phase 3 features (docs/DESIGN.md section 4)."""
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from concession_watch import p3_features as F

SW = Path(__file__).resolve().parent.parent
PANEL = SW / "data" / "panel.parquet"
T = date(2023, 6, 1)
VOL = ["items", "quantity", "nic_gbp", "family_items", "family_quantity", "family_nic_gbp", "paid_price_pence"]


def _months_before(m: date, k: int) -> date:
    i = m.year * 12 + m.month - 1 - k
    return date(i // 12, i % 12 + 1, 1)


@pytest.fixture(scope="module")
def small_panel():
    if not PANEL.exists():
        pytest.skip("panel not built")
    p = pl.read_parquet(PANEL).filter(pl.col("month") >= date(2020, 6, 1))
    keep = p.select("vmpp").unique().sort("vmpp").gather_every(6)   # every sixth pack: fast, still thousands of rows
    return p.join(keep, on="vmpp")


def _truncate(p: pl.DataFrame, t: date) -> pl.DataFrame:
    """What was public once month t's concession list was final and the Tariff for t+1 was out."""
    nxt = _months_before(t, -1)
    last_volume = _months_before(t, F.VOLUME_LAG)
    q = p.filter(pl.col("month") <= nxt)
    future = pl.col("month") > t
    q = q.with_columns(
        pl.when(future).then(False).otherwise(pl.col("conceded")).alias("conceded"),
        pl.when(future).then(None).otherwise(pl.col("concession_pence")).alias("concession_pence"),
        *[pl.when(pl.col("month") > last_volume).then(None).otherwise(pl.col(c)).alias(c) for c in VOL])
    return q


def test_features_do_not_change_when_the_future_is_removed(small_panel):
    full = F.build(small_panel).filter(pl.col("month") == T).sort("vmpp")
    cut = F.build(_truncate(small_panel, T)).filter(pl.col("month") == T).sort("vmpp")
    assert full.height == cut.height > 300
    for c in F.ALL:
        a, b = full[c].cast(pl.Float64).to_numpy(), cut[c].cast(pl.Float64).to_numpy()
        assert np.allclose(a, b, equal_nan=True), f"feature {c} uses information from after month t"


def test_the_check_catches_a_planted_leak(small_panel):
    """Canary: a feature built from next month's concession must fail the same comparison."""
    def leaky(p):
        nxt = p.select("vmpp", pl.col("month").dt.offset_by("-1mo"), pl.col("conceded").cast(pl.Float64).alias("leak"))
        return p.join(nxt, on=["vmpp", "month"], how="left").filter(pl.col("month") == T).sort("vmpp")["leak"].fill_null(0).to_numpy()
    assert not np.allclose(leaky(small_panel), leaky(_truncate(small_panel, T)))


def test_volume_features_are_lagged():
    assert F.VOLUME_LAG >= 3


def test_shuffled_date_canary():
    """If outcomes are detached from their dates, a strong score must fall to the base rate."""
    if not F.OUT.exists():
        pytest.skip("features not built")
    f = pl.read_parquet(F.OUT).filter((pl.col("month") >= date(2023, 1, 1)) & (pl.col("month") < date(2024, 1, 1))
                                      & pl.col("y_next1").is_not_null() & (pl.col("spine_source") == "tariff_file"))
    y = f["y_next1"].cast(pl.Int8).to_numpy()
    score = f["conc_t"].to_numpy() * 100.0 + f["conc_cnt12"].to_numpy()
    top = np.argsort(-score)[:500]
    real = y[top].mean()
    shuffled = np.random.default_rng(1).permutation(y)[top].mean()
    assert real > 0.5 and shuffled < 3 * y.mean() + 0.02
