"""Upgrade run: the extra warning signs use nothing from after the month they describe, and the upgraded
model's holdout is scored once. Also: every published file carries the new project name."""
import json
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from concession_watch import p3_features as F
from concession_watch import p8_features as F8
from concession_watch import takeda

SW = Path(__file__).resolve().parent.parent
T = date(2024, 6, 1)
NEW = F8.GAP + F8.SEASON2 + F8.SUPPLY_UK + F8.INTL


@pytest.fixture(scope="module")
def panel():
    p = pl.read_parquet(SW / "data" / "panel.parquet")
    keep = p.filter(pl.col("vmpp").is_in(p["vmpp"].unique().sort().gather_every(6)))   # every sixth pack: fast
    return keep


def test_no_look_ahead_in_new_features(panel):
    ev = F8.load_events()
    ff = F8.feed_start(ev)
    full = F8.build(panel, ev, ff).filter(pl.col("month") == T).sort("vmpp").select(["vmpp"] + NEW)
    cut_panel = panel.filter(pl.col("month") <= date(2024, 7, 1)).with_columns(   # month T plus the already-published Tariff for T+1
        pl.when(pl.col("month") > T).then(None).otherwise(pl.col("conceded")).alias("conceded"),
        pl.when(pl.col("month") > T).then(None).otherwise(pl.col("concession_pence")).alias("concession_pence"))
    cut_events = ev.filter(pl.col("start") <= date(2024, 6, 30))
    cut = F8.build(cut_panel, cut_events, ff).filter(pl.col("month") == T).sort("vmpp").select(["vmpp"] + NEW)
    assert full.height == cut.height > 100
    for c in NEW:
        assert full[c].to_list() == cut[c].to_list(), c


def test_gap_is_tariff_next_against_last_concession_price(panel):
    f = F8.build(panel, F8.load_events().head(0)).filter(pl.col("gap_next_lastconc").is_not_null())
    assert f.height > 1000
    # a pack whose next Tariff price is at or above its last concession price is "priced in"
    assert f.filter((pl.col("gap_next_lastconc") >= 0) != (pl.col("priced_in") == 1)).height == 0


def test_snapshot_signals_are_not_in_the_published_model():
    v = json.loads((SW / "data" / "audit" / "p8_validation.json").read_text())
    assert not set(v["v2_features"]) & set(F8.SUPPLIERS + F8.INTL)
    assert set(F.ALL) <= set(v["v2_features"])


def test_upgraded_holdout_scored_on_the_same_rows_as_before():
    h = SW / "data" / "audit" / "p8_holdout.json"
    if not h.exists():
        pytest.skip("upgraded holdout not scored yet")
    r = json.loads(h.read_text())
    old = json.loads((SW / "data" / "audit" / "p4_holdout_after_extra_exclusions.json").read_text())
    assert r["holdout_rows"] == old["rows_kept"] == 77305
    assert len(r["commit_before_scoring"]) == 40


def test_one_test_size_everywhere():
    """QA 18 Nov: 77,305 and 77,908 both appeared. Published figures use the 77,305 rows left after exclusions."""
    site = (SW / "site" / "index.html").read_text()
    assert "77,908" not in site.replace("scored on 77,908", "")
    d = json.loads((SW / "data" / "audit" / "p4_holdout_after_extra_exclusions.json").read_text())
    assert sum(b["n"] for b in d["gbm_calibration"]["bins"]) == d["rows_kept"]


def test_renamed_everywhere_user_facing():
    for f in [SW / "site" / "index.html", SW / "README.md", SW / "reports" / "FINAL.md", SW / "reports" / "COST_BRIEF.md"]:
        text = f.read_text()
        assert "Concession Watch" in text, f.name
        assert "Shortage Watch" not in text.replace("Formerly Shortage Watch", "").replace("(Shortage Watch until 23 Nov 2026)", ""), f.name


def test_pack_size_in_every_watchlist_name():
    w = json.loads((SW / "data" / "audit" / "p5_watchlist.json").read_text())
    labels = [r["label"] for r in w["top50_new"]]
    assert all(l.rstrip().endswith(")") for l in labels)
    assert len(set(labels)) == len(labels)
    takeda.assert_no_leak([r["name"] for r in w["top50_new"]])
