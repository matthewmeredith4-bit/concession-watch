"""Employer-conflict exclusions (Takeda family), driven by config/exclusions.yaml."""
from __future__ import annotations

import re
from functools import lru_cache

import polars as pl
import yaml

from .paths import CONFIG


@lru_cache(maxsize=1)
def load() -> dict:
    cfg = yaml.safe_load((CONFIG / "exclusions.yaml").read_text())
    cfg["company_re"] = re.compile(
        r"(?<![a-z0-9])(?:" + "|".join(c["pattern"] for c in cfg["companies"]) + r")(?![a-z0-9])", re.I
    )
    cfg["asset_re"] = re.compile(
        r"(?<![a-z0-9])(?:" + "|".join(a["pattern"] for a in cfg["assets"]) + r")(?![a-z0-9])", re.I
    )
    return cfg


# Free-text columns: only company patterns apply here (see config/exclusions.yaml).
FREE_TEXT_COLS = {"indication", "snippet", "text", "file_description", "goal_date_text"}


def _flat(v) -> str | None:
    return "; ".join(x for x in v if x) if isinstance(v, list) else v


def exclusion_reason(*names: str | None, free_text: tuple = ()) -> str | None:
    """Reason string if a Takeda-family company (any text) or asset (names only) is named."""
    cfg = load()
    for t in list(names) + list(free_text):
        if t:
            m = cfg["company_re"].search(t)
            if m:
                return f"{cfg['reason_code']}:company:{m.group(0).lower()}"
    for t in names:
        if t:
            m = cfg["asset_re"].search(t)
            if m:
                return f"{cfg['reason_code']}:asset:{m.group(0).lower()}"
    return None


def is_excluded(*names: str | None, free_text: tuple = ()) -> bool:
    return exclusion_reason(*names, free_text=free_text) is not None


def row_reason(row: dict) -> str | None:
    """Exclusion reason for a row dict, treating FREE_TEXT_COLS as free text."""
    names = [_flat(v) for k, v in row.items() if k not in FREE_TEXT_COLS and isinstance(v, (str, list))]
    free = [_flat(v) for k, v in row.items() if k in FREE_TEXT_COLS and isinstance(v, (str, list))]
    return exclusion_reason(*names, free_text=tuple(free))


def split_excluded(df: pl.DataFrame, text_cols: list[str] | None = None) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Split a frame into (kept, dropped) over all string and string-list columns.

    Dropped rows carry `exclusion_reason`; they are counted in reports but never
    written to the stage Parquet. `text_cols` is accepted for readability only.
    """
    cols = [c for c, t in df.schema.items() if t == pl.Utf8 or t == pl.List(pl.Utf8)]
    reasons = [row_reason(r) for r in df.select(cols).iter_rows(named=True)]
    df = df.with_columns(pl.Series("exclusion_reason", reasons, dtype=pl.Utf8))
    kept = df.filter(pl.col("exclusion_reason").is_null()).drop("exclusion_reason")
    dropped = df.filter(pl.col("exclusion_reason").is_not_null())
    return kept, dropped
