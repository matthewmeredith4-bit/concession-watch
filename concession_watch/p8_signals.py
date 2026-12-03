"""Upgrade run (24 Nov 2026): public supply signals, staged as small tables.

  python -m concession_watch.p8_signals news    # CPE Dispensing & Supply news listing (titles + dates)
  python -m concession_watch.p8_signals rest    # SSPs, openFDA shortages, EMA catalogue, DHSC statistics

Everything is public and fetched through the polite cached client (cpe.org.uk at one request
per 10 seconds, as its robots.txt asks). Nothing here fills a gap: a source that does not
answer is recorded as unavailable.
"""
from __future__ import annotations

import io
import json
import re
import sys
from datetime import date, datetime

import polars as pl
from bs4 import BeautifulSoup

from .fetch import SW, get
from .sources import SSP

STAGE = SW / "data" / "stage"
AUDIT = SW / "data" / "audit"
CPE_NEWS = "https://cpe.org.uk/our-latest-news-category/dispensing-and-supply/"
FDA = "https://api.fda.gov/drug/shortages.json"
EMA = "https://www.ema.europa.eu/en/documents/report/shortages-output-json-report_en.json"
DHSC_COLLECTION = "https://www.gov.uk/government/collections/medicine-supply-disruption-statistics-uk"


def _write(df: pl.DataFrame, name: str) -> None:
    out = STAGE / name
    tmp = out.with_suffix(".tmp")
    df.write_parquet(tmp, compression="zstd")
    tmp.replace(out)
    print(name, df.height, "rows")


def news(max_pages: int = 400) -> None:
    rows, page, last = [], 1, None
    while page <= (last or max_pages):
        url = CPE_NEWS if page == 1 else f"{CPE_NEWS}page/{page}/"
        try:
            soup = BeautifulSoup(get(url, max_age_s=7 * 86400 if page > 3 else 6 * 3600), "lxml")
        except Exception as e:  # blocked or missing: stop, keep what we have
            print("stopped at page", page, type(e).__name__, e)
            break
        if last is None:
            nums = [int(m.group(1)) for a in soup.find_all("a", href=True)
                    for m in [re.search(r"/page/(\d+)/", a["href"])] if m]
            last = max(nums) if nums else 1
        for a in soup.find_all("a", class_="news-card", href=True):
            h, d = a.find("h3"), a.find(class_="date")
            rows.append({"title": h.get_text(" ", strip=True) if h else "", "date_raw": d.get_text(" ", strip=True) if d else "",
                         "url": a["href"], "page": page})
        if page % 10 == 0:
            print("page", page, "of", last, len(rows), flush=True)
        page += 1
    df = pl.DataFrame(rows).unique(subset=["url"], keep="first")
    _write(df, "cpe_supply_news.parquet")


def _d(s: str, fmt: str):
    try:
        return datetime.strptime(s.strip(), fmt).date()
    except Exception:
        return None


def rest() -> None:
    status = {}
    # --- Serious Shortage Protocols (NHSBSA)
    try:
        soup = BeautifulSoup(get(SSP, max_age_s=86400), "lxml")
        rows = []
        for table in soup.find_all("table"):
            for tr in table.find_all("tr")[1:]:
                c = [x.get_text(" ", strip=True).replace("\xa0", " ") for x in tr.find_all(["td", "th"])]
                if len(c) >= 2 and c[0].upper().startswith("SSP"):
                    rows.append({"ssp": c[0], "cells": json.dumps(c[1:])})
        _write(pl.DataFrame(rows), "ssp.parquet")
        status["ssp"] = {"status": "ok", "rows": len(rows)}
    except Exception as e:
        status["ssp"] = {"status": f"not_available: {type(e).__name__}"}
    # --- openFDA drug shortages (US)
    try:
        recs, skip = [], 0
        while True:
            r = json.loads(get(f"{FDA}?limit=1000&skip={skip}", max_age_s=86400))
            for x in r["results"]:
                recs.append({"generic_name": x.get("generic_name"), "status": x.get("status"),
                             "initial_posting_date": _d(x.get("initial_posting_date") or "", "%m/%d/%Y"),
                             "update_date": _d(x.get("update_date") or "", "%m/%d/%Y"),
                             "change_date": _d(x.get("change_date") or "", "%m/%d/%Y"),
                             "discontinued_date": _d(x.get("discontinued_date") or "", "%m/%d/%Y"),
                             "dosage_form": x.get("dosage_form"),
                             "substance": "; ".join((x.get("openfda") or {}).get("substance_name", []))})
            skip += 1000
            if skip >= r["meta"]["results"]["total"]:
                break
        _write(pl.DataFrame(recs), "fda_shortages.parquet")
        status["openfda"] = {"status": "ok", "rows": len(recs)}
    except Exception as e:
        status["openfda"] = {"status": f"not_available: {type(e).__name__}"}
    # --- EMA shortages catalogue
    try:
        d = json.loads(get(EMA, max_age_s=86400))["data"]
        rows = [{"medicine": x.get("medicine_affected"), "inn": x.get("international_non_proprietary_name_inn_or_common_name"),
                 "status": x.get("supply_shortage_status"), "start": _d(x.get("start_of_shortage_date") or "", "%d/%m/%Y"),
                 "first_published": _d(x.get("first_published_date") or "", "%d/%m/%Y")} for x in d]
        _write(pl.DataFrame(rows), "ema_shortages.parquet")
        status["ema"] = {"status": "ok", "rows": len(rows)}
    except Exception as e:
        status["ema"] = {"status": f"not_available: {type(e).__name__}"}
    # --- DHSC medicine supply disruption statistics (aggregate, monthly)
    try:
        page = get(DHSC_COLLECTION, max_age_s=86400).decode("utf8", "ignore")
        rel = sorted(set(re.findall(r'href="(/government/statistics/medicine-supply-disruption-statistics[^"]*)"', page)))[-1]
        sub = get("https://www.gov.uk" + rel, max_age_s=86400).decode("utf8", "ignore")
        ods = re.findall(r'href="(https://assets\.publishing\.service\.gov\.uk/[^"]*\.ods)"', sub)[0]
        raw = SW / "data" / "raw" / "dhsc_supply_stats.ods"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_bytes(get(ods, max_age_s=86400))
        import pandas as pd   # needs odfpy: uv run --with odfpy
        t = pd.read_excel(raw, sheet_name="Table_1", engine="odf", header=None)
        rows = []
        for a, b, c in t.itertuples(index=False):
            try:
                rows.append({"month": datetime.strptime(str(a).strip(), "%B %Y").date(), "supply_issue_notifications": int(b),
                             "discontinuation_notifications": int(c)})
            except (ValueError, TypeError):
                continue
        _write(pl.DataFrame(rows), "dhsc_monthly.parquet")
        status["dhsc_stats"] = {"status": "ok", "release": rel, "file": ods, "months": len(rows)}
    except Exception as e:
        status["dhsc_stats"] = {"status": f"not_available: {type(e).__name__}: {e}"}
    (AUDIT / "p8_signal_sources.json").write_text(json.dumps(status, indent=1, default=str))
    print(status)


if __name__ == "__main__":
    {"news": news, "rest": rest}[sys.argv[1]]()
