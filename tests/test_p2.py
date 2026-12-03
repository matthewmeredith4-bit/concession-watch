from datetime import date
from pathlib import Path

import polars as pl
import pytest

from concession_watch import takeda
from concession_watch.p2_concessions import name_variants, norm_name, pack_number, price_pence
from concession_watch.p2_panel import generic_equivalent

SW = Path(__file__).resolve().parent.parent
PANEL = SW / "data" / "panel.parquet"


def test_name_normalisation():
    assert norm_name("Naproxen 500mg gastro- resistant  tablets") == "naproxen 500mg gastro-resistant tablets"
    assert norm_name("Digoxin 125mcg tablets") == "digoxin 125microgram tablets"
    assert "co-tenidone 100mg/25mg tablets" in name_variants(norm_name("Co-Tenidone 100/25mg tablets"))
    assert "ropinirole 500microgram tablets" in name_variants(norm_name("Ropinirole 0.5mg tablets"))
    assert pack_number("100ml") == 100 and pack_number("x") is None
    assert price_pence("£6.85") == 685


def test_generic_equivalent():
    assert generic_equivalent("0206020A0BBAAAA") == "0206020A0AAAAAA"
    assert generic_equivalent(None) is None


def test_takeda_flags():
    assert takeda.name_flag("Pantoprazole 20mg gastro-resistant tablets")
    assert takeda.name_flag("Leuprorelin 3.75mg powder")
    assert not takeda.name_flag("Amlodipine 5mg tablets")
    assert takeda.supplier_flag("Takeda UK Ltd") and not takeda.supplier_flag("Teva UK Ltd")


@pytest.fixture(scope="module")
def panel():
    if not PANEL.exists():
        pytest.skip("panel not built")
    return pl.read_parquet(PANEL)


def test_panel_key_unique(panel):
    assert panel.select("month", "vmpp").is_duplicated().sum() == 0


def test_publishable_has_no_takeda_family(panel):
    """Fails if any Takeda-family product could reach a published output."""
    pub = takeda.publishable(panel)
    assert pub.filter("takeda_family").height == 0
    names = pub["name"].drop_nulls().unique().to_list() + pub["vtm_name"].drop_nulls().unique().to_list()
    takeda.assert_no_leak(names)
    with pytest.raises(ValueError):
        takeda.publishable(panel.drop("takeda_family"))


def test_leak_detector_fires():
    with pytest.raises(AssertionError):
        takeda.assert_no_leak(["Amlodipine 5mg tablets", "Lansoprazole 30mg capsules"])


def test_targets_match_concessions(panel):
    conc = pl.read_parquet(SW / "data" / "stage" / "concessions.parquet").filter(pl.col("vmpp").is_not_null())
    keys = set(conc.select("month", "vmpp").rows())
    s = panel.filter(pl.col("y_next1").is_not_null()).sample(3000, seed=1)
    for month, vmpp, y in s.select("month", "vmpp", "y_next1").rows():
        nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
        assert y == ((nxt, vmpp) in keys)


def test_no_stand_in_price_in_concession_months(panel):
    """The implied price equals the concession price in concession months, so it must never be
    used as the Tariff price there."""
    assert panel.filter((pl.col("price_source") == "epd_implied") & pl.col("conceded")).height == 0


def test_concession_above_tariff_price(panel):
    q = panel.filter(pl.col("conceded") & (pl.col("price_source") == "tariff_file"))
    assert (q["concession_pence"] >= q["price_pence"]).mean() > 0.97


def test_no_flagged_product_in_any_output():
    """Scan everything a reader could be shown: reports, audit files, saved scores."""
    for folder, pats in (("reports", ("*.md",)), ("data/audit", ("*.json", "*.csv"))):
        for pat in pats:
            for f in (SW / folder).glob(pat):
                hits = takeda.leaks_in_text(f.read_text())
                assert not hits, f"{f.name} mentions flagged products: {hits[:5]}"
    assert not takeda.leaks_in_text((SW / "SOURCES.md").read_text())
    scores = SW / "data" / "stage" / "holdout_scores.parquet"
    if scores.exists():
        pub = pl.read_parquet(SW / "data" / "stage" / "holdout_scores_published.parquet")
        assert not set(pub["vmpp"]) & takeda.flagged_vmpps()
