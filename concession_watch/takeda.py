"""Takeda-family flag for Concession Watch (employer-conflict rule, docs/DESIGN.md section 2).

A product is flagged when any of these holds, using public information only:
  1. its name matches the repo-level exclusion list (config/exclusions.yaml, copied from FDA Decision Edge);
  2. its name matches the UK supplement (config/exclusions_uk.yaml);
  3. dm+d lists a Takeda-family company as supplier of any brand or generic of the same
     presentation (supplier names matched against the repo-level company patterns).
Flagged rows stay in the data with takeda_family = true and must never be published:
`publishable()` is the only door to outputs, and tests/test_p2.py fails on leakage.
"""
from __future__ import annotations

import functools
import re

import polars as pl
import yaml

from .common import exclusions as repo_excl
from .fetch import ROOT, SW


def _rx(entries) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(e["pattern"] for e in entries) + r")\b", re.I)


@functools.lru_cache(maxsize=1)
def patterns() -> tuple[re.Pattern, re.Pattern, re.Pattern]:
    """(asset/name pattern, company pattern) from the repo list plus the UK supplement."""
    base = yaml.safe_load((ROOT / "config" / "exclusions.yaml").read_text())
    uk = yaml.safe_load((SW / "config" / "exclusions_uk.yaml").read_text())
    assets = list(base.get("assets", [])) + list(uk.get("assets", []))
    companies = list(base.get("companies", [])) + list(uk.get("companies", []))
    return _rx(assets + companies), _rx(companies), _rx(assets)


@functools.lru_cache(maxsize=None)
def name_flag(name: str | None) -> bool:
    if not name:
        return False
    if repo_excl.is_excluded(name):
        return True
    return bool(patterns()[0].search(name))


@functools.lru_cache(maxsize=None)
def supplier_flag(supplier: str | None) -> bool:
    return bool(supplier) and bool(patterns()[1].search(supplier))


def publishable(df: pl.DataFrame) -> pl.DataFrame:
    """The only route from data to anything Matt or anyone else will see."""
    if "takeda_family" not in df.columns:
        raise ValueError("refusing to publish a table without a takeda_family column")
    return df.filter(~pl.col("takeda_family"))


@functools.lru_cache(maxsize=1)
def flagged_names() -> frozenset:
    """Exact names of every flagged pack (name-list and supplier-rule flags alike)."""
    f = SW / "data" / "stage" / "pack_dim.parquet"
    if not f.exists():
        return frozenset()
    d = pl.read_parquet(f).filter(pl.col("takeda_family"))
    return frozenset(n.lower() for n in d["name"].drop_nulls().to_list())


def flagged_vmpps() -> frozenset:
    f = SW / "data" / "stage" / "pack_dim.parquet"
    return frozenset(pl.read_parquet(f).filter(pl.col("takeda_family"))["vmpp"].to_list()) if f.exists() else frozenset()


def leaks_in_text(text: str) -> list[str]:
    """Flagged product names or pattern hits found anywhere in a block of text."""
    low = text.lower()
    hits = {n for n in flagged_names() if n in low}
    # product and molecule patterns only: the reports may name the companies when describing the rule
    hits |= {m.group(0).lower() for m in patterns()[2].finditer(text)}
    return sorted(hits)


def assert_no_leak(texts) -> None:
    name_rx = patterns()[0]
    exact = flagged_names()
    bad = sorted({t for t in texts if t and (name_rx.search(t) or repo_excl.is_excluded(t) or t.lower() in exact)})
    if bad:
        raise AssertionError(f"Takeda-family product in published output: {bad[:5]}")
