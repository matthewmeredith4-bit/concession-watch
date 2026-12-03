"""Upgrade run (24 Nov 2026): the extra warning signs, added to the Phase 3 feature table.

Groups (each tested on its own on validation data, see p8_model.py):
  GAP        Tariff price for t+1 against the pack's most recent concession price (public: both)
  SEASON2    calendar month of the month being predicted and the Category M quarterly reset cycle
  SSP_F      a Serious Shortage Protocol for the same molecule (NHSBSA list, dated, Oct 2019 on)
  NEWS_F     Medicine Supply Notifications / MHRA recall notices for the same molecule as relayed in
             CPE's public news feed. The feed only reaches back to late 2024, so these are unknown
             (null) before then and cannot be fitted or tuned on the training or validation years
  SUPPLIERS  dm+d-listed suppliers per product. SNAPSHOT of mid-2026: look-ahead for past months
  INTL       molecule on the US FDA or EMA shortage list. SNAPSHOT lists: records resolved long ago
             are gone, so past months only see shortages that are still open today (look-ahead)
Only GAP, SEASON2 and SUPPLY_UK are point-in-time and eligible for the published model.

Timing rule, as in Phase 3: a row for month t may use anything public by the first days of
t+1 (month t's final concession list, the Tariff for t+1, notices dated up to the end of t).
`build(panel, events)` is pure; tests/test_p8.py truncates both inputs at a month T and checks
that the rows for T do not change.

    uv run python -m concession_watch.p8_features
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime

import polars as pl

from . import p3_features as F
from .fetch import SW

OUT = SW / "data" / "features_v2.parquet"
STAGE = SW / "data" / "stage"

GAP = ["gap_next_lastconc", "gap_now_lastconc", "next_vs_tariff_at_lastconc", "priced_in", "lastconc_uplift"]
SEASON2 = ["target_moy", "catm_reset_next", "months_to_reset"]
SSP_F = ["ssp_live_t", "ssp_12"]
NEWS_F = ["msn_3", "msn_12", "recall_12", "mkt_msn_t"]
SUPPLY_UK = SSP_F + NEWS_F
SUPPLIERS = ["n_suppliers_generic_2026", "n_suppliers_family_2026"]
INTL = ["fda_listed_t", "ema_listed_t"]
HONEST = GAP + SEASON2 + SUPPLY_UK

# US names for the same molecule (openFDA uses USAN, the Drug Tariff uses BAN/rINN)
US_NAMES = {"paracetamol": "acetaminophen", "salbutamol": "albuterol", "adrenaline": "epinephrine",
            "noradrenaline": "norepinephrine", "pethidine": "meperidine", "glyceryl trinitrate": "nitroglycerin",
            "lidocaine": "lidocaine", "furosemide": "furosemide", "aciclovir": "acyclovir",
            "ciclosporin": "cyclosporine", "rifampicin": "rifampin", "isoprenaline": "isoproterenol",
            "suxamethonium": "succinylcholine", "bendroflumethiazide": "bendroflumethiazide",
            "colecalciferol": "cholecalciferol", "torasemide": "torsemide", "glibenclamide": "glyburide",
            "hyoscine": "scopolamine", "beclometasone": "beclomethasone", "amfetamine": "amphetamine",
            "dexamfetamine": "dextroamphetamine", "lisdexamfetamine": "lisdexamfetamine",
            "methylphenidate": "methylphenidate", "levothyroxine": "levothyroxine", "ciclesonide": "ciclesonide",
            "cefalexin": "cephalexin", "clomifene": "clomiphene", "estradiol": "estradiol",
            "phenobarbital": "phenobarbital", "sulfasalazine": "sulfasalazine", "trimeprazine": "trimeprazine"}
STOP = {"water", "sodium", "glucose", "oxygen", "generic", "other"}


def mol_key(vtm: str | None, name: str | None) -> str:
    """Lower-case molecule key: the dm+d VTM name, else the pack name up to its first digit."""
    s = (vtm or "").strip().lower()
    if not s and name:
        s = re.split(r"\s\d", name.lower(), maxsplit=1)[0].strip()
    return s


def _terms(key: str) -> list[str]:
    """Search terms for a molecule key. A combination ("a + b") must have every part present."""
    return [p.strip() for p in key.split("+") if len(p.strip()) >= 5 and p.strip() not in STOP]


def _mentions(text: str, terms: list[str]) -> bool:
    return bool(terms) and all(re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", text) for t in terms)


def _parse_date(s: str):
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s.strip())
    for fmt in ("%d %B %Y", "%d %b %Y", "%d %b %y", "%B %d, %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def load_events() -> pl.DataFrame:
    """One row per dated public notice: kind (msn | recall | ssp | fda | ema), start, end (if known), text."""
    rows = []
    f = STAGE / "cpe_supply_news.parquet"
    if f.exists():
        for t, d in pl.read_parquet(f).select("title", "date_raw").rows():
            dt, low = _parse_date(d), t.lower()
            if dt is None:
                continue
            if low.startswith("medicine supply notification") or low.startswith("medicines supply notification"):
                rows.append(("msn", dt, None, low))
            elif re.match(r"(mhra )?(class \d|drug alert|national patient safety|company[- ]led)", low) or "recall" in low[:60]:
                rows.append(("recall", dt, None, low))
    f = STAGE / "ssp.parquet"
    if f.exists():
        for name, cells in pl.read_parquet(f).rows():
            txt = json.loads(cells)[0]
            m = re.match(r"\s*(\d{1,2} \w+ \d{2,4})\s+to\s+(\d{1,2} \w+ \d{2,4})", txt)
            if not m:
                continue
            a, b = _parse_date(m.group(1)), _parse_date(m.group(2))
            v = re.search(r"revised end date is now (\d{1,2} \w+ \d{2,4})", txt)
            if v and _parse_date(v.group(1)):
                b = _parse_date(v.group(1))
            if a:
                rows.append(("ssp", a, b, re.sub(r"\(pdf.*", "", name.lower())))
    f = STAGE / "fda_shortages.parquet"
    if f.exists():
        d = pl.read_parquet(f).filter(pl.col("status") == "Current")
        for g, s, a in d.select("generic_name", "substance", "initial_posting_date").rows():
            if a:
                rows.append(("fda", a, None, f"{g or ''} ; {s or ''}".lower()))
    f = STAGE / "ema_shortages.parquet"
    if f.exists():
        for med, inn, st, a, fp in pl.read_parquet(f).rows():
            when = fp or a
            if when and "ongoing" in (st or "").lower():
                rows.append(("ema", when, None, f"{med or ''} ; {inn or ''}".lower()))
    return pl.DataFrame(rows, schema={"kind": pl.String, "start": pl.Date, "end": pl.Date, "text": pl.String}, orient="row")


def _first(d: date) -> date:
    return date(d.year, d.month, 1)


def _months(a: date, b: date):
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        yield date(y, m, 1)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def molecule_months(keys: list[str], events: pl.DataFrame, last: date) -> pl.DataFrame:
    """(mol, month, kind) -> count of notices dated in that month (msn, recall, ssp starts) and
    months in which an SSP / FDA / EMA listing was live. Nothing after `last` is produced."""
    out = []
    ev = events.rows()
    for k in keys:
        terms = _terms(k)
        us = [US_NAMES.get(t, t) for t in terms]
        if not terms:
            continue
        for kind, a, b, text in ev:
            if not _mentions(text, us if kind == "fda" else terms):
                continue
            if _first(a) > last:
                continue
            out.append((k, _first(a), kind + "_start", 1))
            if kind in ("ssp", "fda", "ema"):
                for m in _months(a, min(b or last, last)):
                    out.append((k, m, kind + "_live", 1))
    d = pl.DataFrame(out, schema={"mol": pl.String, "month": pl.Date, "what": pl.String, "n": pl.Int32}, orient="row")
    return d.group_by("mol", "month", "what").agg(pl.col("n").sum())


def feed_start(events: pl.DataFrame) -> date | None:
    """First month from which the relayed-notice feed is continuous (every later month has a notice)."""
    n = events.filter(pl.col("kind").is_in(["msn", "recall"]))
    if not n.height:
        return None
    have = set(n.with_columns(pl.col("start").dt.truncate("1mo"))["start"].to_list())
    m = start = max(have)
    while m in have:
        start = m
        m = date(m.year - (m.month == 1), (m.month - 2) % 12 + 1, 1)
    return start


def build(panel: pl.DataFrame, events: pl.DataFrame | None = None, first_feed: date | None = None) -> pl.DataFrame:
    f = F.build(panel)
    last = panel["month"].max()
    # ---- GAP: next month's Tariff price against the most recent concession price (through month t)
    p = panel.select("vmpp", "month", "conceded", "concession_pence", "tariff_price_pence",
                     "n_suppliers_generic_2026", "n_suppliers_family_2026").sort("vmpp", "month")
    ok = pl.col("conceded") & (pl.col("concession_pence") > 0)
    p = p.with_columns(
        pl.when(ok).then(pl.col("concession_pence").log()).forward_fill().over("vmpp").alias("lc"),
        pl.when(ok & (pl.col("tariff_price_pence") > 0)).then(pl.col("tariff_price_pence").log())
        .forward_fill().over("vmpp").alias("lt_at_c"))
    f = f.join(p.select("vmpp", "month", "lc", "lt_at_c", *SUPPLIERS), on=["vmpp", "month"], how="left")
    nxt = pl.col("log_price") + pl.col("d_next")
    f = f.with_columns(
        (nxt - pl.col("lc")).alias("gap_next_lastconc"),
        (pl.col("log_price") - pl.col("lc")).alias("gap_now_lastconc"),
        (nxt - pl.col("lt_at_c")).alias("next_vs_tariff_at_lastconc"),
        pl.when(pl.col("lc").is_null() | nxt.is_null()).then(None).otherwise((nxt >= pl.col("lc") - 1e-9).cast(pl.Int8)).alias("priced_in"),
        (pl.col("lc") - pl.col("lt_at_c")).alias("lastconc_uplift"))
    # ---- SEASON2
    tm = pl.col("month").dt.offset_by("1mo").dt.month()
    f = f.with_columns(tm.cast(pl.Int8).alias("target_moy"), ((tm - 1) % 3 == 0).cast(pl.Int8).alias("catm_reset_next"),
                       ((3 - (tm - 1) % 3) % 3).cast(pl.Int8).alias("months_to_reset"))
    # ---- supply notices for the same molecule
    f = f.with_columns(pl.struct("vtm_name", "name").map_elements(
        lambda s: mol_key(s["vtm_name"], s["name"]), return_dtype=pl.String).alias("mol"))
    events = load_events() if events is None else events
    events = events.filter(pl.col("start") < date(last.year + (last.month == 12), last.month % 12 + 1, 1))
    mm = molecule_months(sorted(set(f["mol"].drop_nulls().to_list())), events, last)
    wide = mm.pivot(on="what", index=["mol", "month"], values="n").fill_null(0) if mm.height else pl.DataFrame(
        schema={"mol": pl.String, "month": pl.Date})
    for c in ("msn_start", "recall_start", "ssp_start", "ssp_live", "fda_live", "ema_live"):
        if c not in wide.columns:
            wide = wide.with_columns(pl.lit(0, dtype=pl.Int32).alias(c))
    base = f.select("mol", "month").unique()

    def window(col: str, k: int, name: str) -> pl.DataFrame:
        parts = [wide.select("mol", pl.col("month").dt.offset_by(f"{j}mo"), pl.col(col)) for j in range(k)]
        return pl.concat(parts).group_by("mol", "month").agg(pl.col(col).sum().alias(name))

    for col, k, name in (("msn_start", 3, "msn_3"), ("msn_start", 12, "msn_12"), ("recall_start", 12, "recall_12"),
                         ("ssp_start", 12, "ssp_12"), ("ssp_live", 1, "ssp_live_t"), ("fda_live", 1, "fda_listed_t"),
                         ("ema_live", 1, "ema_listed_t")):
        base = base.join(window(col, k, name), on=["mol", "month"], how="left")
    base = base.fill_null(0)
    f = f.join(base, on=["mol", "month"], how="left")
    mk = events.filter(pl.col("kind") == "msn").with_columns(pl.col("start").dt.truncate("1mo").alias("month")) \
        .group_by("month").agg(pl.len().alias("mkt_msn_t"))
    f = f.join(mk, on="month", how="left").with_columns(pl.col("mkt_msn_t").fill_null(0))
    # notices only count from the first month the feed covers: before that the answer is "unknown", not "none"
    first_feed = first_feed or feed_start(events)
    for c in ("msn_3", "msn_12", "recall_12", "mkt_msn_t"):
        known = pl.lit(False) if first_feed is None else (pl.col("month") >= first_feed)
        f = f.with_columns(pl.when(known).then(pl.col(c)).otherwise(None).alias(c))
    return f.drop("lc", "lt_at_c")


def main():
    panel = pl.read_parquet(SW / "data" / "panel.parquet")
    ev = load_events()
    print(ev.group_by("kind").agg(pl.len(), pl.col("start").min().alias("first"), pl.col("start").max().alias("last")))
    ff = feed_start(ev)
    print("relayed-notice feed continuous from", ff)
    f = build(panel, ev, ff)
    tmp = OUT.with_suffix(".parquet.tmp")
    f.write_parquet(tmp, compression="zstd")
    tmp.replace(OUT)
    m = f.filter((pl.col("spine_source") == "tariff_file") & (pl.col("month") >= F.FIRST_REAL_TARIFF) & ~pl.col("takeda_family"))
    cov = {c: [round(1 - m[c].null_count() / m.height, 3), round(float((m[c].fill_null(0) != 0).mean()), 4)]
           for c in GAP + SEASON2 + SUPPLY_UK + SUPPLIERS + INTL}
    print("rows", f.height, "model rows", m.height)
    print("coverage [share known, share non-zero]:", cov)
    (SW / "data" / "audit" / "p8_feature_coverage.json").write_text(json.dumps(
        {"feed_start": str(ff), "events": ev.group_by("kind").agg(pl.len().alias("n"), pl.col("start").min().cast(pl.String).alias("first"),
                                           pl.col("start").max().cast(pl.String).alias("last")).sort("kind").to_dicts(),
         "coverage_known_nonzero": cov}, indent=1))


if __name__ == "__main__":
    main()
