"""Phase 1 source audit: fetch each source, parse a sample, write data/audit/p1_samples.json.

Run: python -m concession_watch.p1_audit
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone

import polars as pl
from bs4 import BeautifulSoup

from . import sources as S
from .fetch import SW, HttpError, get
from .probe import links

OUT = SW / "data" / "audit" / "p1_samples.json"


def _try(name, fn, audit):
    try:
        audit[name] = {"status": "ok", **fn()}
    except HttpError as e:
        audit[name] = {"status": f"http_{e.status}", "url": e.url}
    except Exception as e:  # recorded, never hidden
        audit[name] = {"status": "error", "error": repr(e)[:300]}
    print(name, audit[name]["status"], flush=True)


def cpe_xlsx():
    df = S.cpe_archive_xlsx()
    return {"url": S.cpe_archive_xlsx_url(), "format": "xlsx", "rows": df.height,
            "from": str(df["month"].min()), "to": str(df["month"].max()),
            "months": df["month"].n_unique(), "vmpp_missing": int(df["vmpp"].null_count()),
            "distinct_vmpp": df["vmpp"].n_unique(), "sample": [str(v) for v in df.row(0)]}


def cpe_html():
    df = S.cpe_archive_html()
    by_year = df.group_by(pl.col("month").dt.year().alias("y")).agg(
        pl.len().alias("rows"), pl.col("month").n_unique().alias("months")).sort("y")
    return {"url": S.CPE_ARCHIVE, "format": "html tables", "rows": df.height,
            "from": str(df["month"].min()), "to": str(df["month"].max()),
            "months": df["month"].n_unique(),
            "rows_by_year": {str(y): [r, m] for y, r, m in by_year.rows()},
            "sample": [str(v) for v in df.row(-1)]}


def tariff():
    files = S.tariff_files()
    months = sorted({f["month"] for f in files})
    full = pl.date_range(months[0], months[-1], "1mo", eager=True).to_list()
    last_csv = [f for f in files if f["ext"] == "csv"][-1]
    first_run = [f for f in files if f["month"].year >= 2019][0]
    new, old = S.read_tariff(last_csv["url"]), S.read_tariff(first_run["url"])
    return {"url": S.PART_VIII, "format": "csv (Jun 2021 on), xlsx (earlier)",
            "files": len(files), "months": len(months), "from": str(months[0]), "to": str(months[-1]),
            "via": {v: sum(f["via"] == v for f in files) for v in ("nhsbsa_page", "wayback_index")},
            "missing_months_since_2019_10": [str(m) for m in full if m not in months and str(m) >= "2019-10"],
            "months_before_2019_10": [str(m) for m in months if str(m) < "2019-10"],
            "latest": {"month": str(last_csv["month"]), "rows": new.height,
                       "categories": dict(new.group_by("category").len().sort("category").rows()),
                       "sample": new.row(1, named=True)},
            "earliest_continuous": {"month": str(first_run["month"]), "url": first_run["url"],
                                    "rows": old.height, "sample": old.row(1, named=True)}}


def catm():
    files = S.catm_files()
    f = files[-1]
    body = get(f["url"])
    return {"url": S.PART_VIII, "format": "csv/xlsx, quarterly plus ad hoc", "files": len(files),
            "from": str(files[0]["month"]), "to": str(files[-1]["month"]),
            "sample_file": f["url"], "sample_bytes": len(body)}


def epd():
    names = sorted(r["name"] for r in S.ckan_resources("english-prescribing-data-epd"))
    recs = S.epd_national(201401)
    return {"url": "https://opendata.nhsbsa.net/dataset/english-prescribing-data-epd",
            "format": "CKAN datastore SQL (national GROUP BY, no bulk download)",
            "from": names[0], "to": names[-1], "months": len(names),
            "sample_month": 201401, "sample_rows": len(recs), "sample": recs[0]}


def pca():
    names = sorted(r["name"] for r in S.ckan_resources("prescription-cost-analysis-pca-monthly-data"))
    last = int(names[-1].split("_")[1])
    recs = S.pca_national(last)
    return {"url": "https://opendata.nhsbsa.net/dataset/prescription-cost-analysis-pca-monthly-data",
            "format": "CKAN datastore SQL", "from": names[0], "to": names[-1], "months": len(names),
            "sample_month": last, "sample_rows": len(recs), "sample": recs[0]}


def mapping():
    df = S.bnf_snomed_mapping()
    amp = df.filter(pl.col("VMP_VMPP_AMP_AMPP") == "AMP").with_columns(
        pl.col("DMD_PRODUCT_DESC").str.extract(r"\(([^()]*)\)\s*$").alias("supplier"))
    per = amp.group_by("BNF_CODE").agg(pl.col("supplier").n_unique().alias("n"))
    return {"url": "https://opendata.nhsbsa.net/dataset/bnf-snomed-mapping", "format": "csv snapshot",
            "snapshot": df["snapshot"][0], "rows": df.height,
            "levels": dict(df.group_by("VMP_VMPP_AMP_AMPP").len().rows()),
            "supplier_parse_rate": round(1 - amp["supplier"].null_count() / amp.height, 4),
            "median_suppliers_per_bnf_code": per["n"].median(),
            "sample": df.filter(pl.col("VMP_VMPP_AMP_AMPP") == "VMPP").row(0, named=True)}


def mhra():
    body = get("https://products.mhra.gov.uk/substance/?substance=AMLODIPINE")
    text = BeautifulSoup(body, "lxml").get_text(" ", strip=True)
    n = len(re.findall(r"PL ?\d{5}/\d{4}", text))
    return {"url": "https://products.mhra.gov.uk/", "format": "client-rendered web app",
            "pl_numbers_in_static_html": n, "loading_placeholder": "Loading results" in text,
            "note": "no product data in served HTML; no documented bulk file or API"}


def ssp():
    df = S.ssp_table()
    return {"url": S.SSP, "format": "html table", "rows": df.height,
            # reference numbers only: product names stay out of audit files (Takeda-family rule)
            "first": {**df.row(-1, named=True), "ssp": df["ssp"][-1].split()[0]},
            "last": {**df.row(0, named=True), "ssp": df["ssp"][0].split()[0]}}


def dhsc_stats():
    col = "https://www.gov.uk/government/collections/medicine-supply-disruption-statistics-uk"
    page = links(col, r"/government/statistics/medicine-supply")[0][1]
    ods = [u for _, u in links(page, r"assets\.publishing") if u.endswith(".ods")][0]
    xml = zipfile.ZipFile(io.BytesIO(get(ods))).read("content.xml").decode("utf8", "replace")
    sheets = re.findall(r'<table:table table:name="([^"]+)"', xml)
    return {"url": col, "latest_release": page, "file": ods, "format": "ods", "sheets": sheets[:12]}


def openfda():
    r = json.loads(get("https://api.fda.gov/drug/shortages.json?limit=1", max_age_s=86400))
    x = r["results"][0]
    return {"url": "https://api.fda.gov/drug/shortages.json", "format": "json api",
            "total": r["meta"]["results"]["total"], "last_updated": r["meta"]["last_updated"],
            "sample": {k: x.get(k) for k in ("generic_name", "status", "initial_posting_date", "update_date")}}


def ema():
    b = get("https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/"
            "medicine-shortages-availability-issues/public-information-medicine-shortages")
    return {"bytes": len(b)}


def ni():
    out = {"url": S.BSO, "format": "html table (concessions), pdf (tariff)"}
    for key, path in (("current", "concessionary-prices/"), ("archive", "concessionary-prices/concessionary-prices-archive/")):
        soup = BeautifulSoup(get(S.BSO + path), "lxml")
        main = soup.find("main") or soup
        trs = [[c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
               for t in main.find_all("table") for tr in t.find_all("tr")]
        heads = [h.get_text(" ", strip=True) for h in main.find_all(["h2", "h3", "h4", "summary", "button"])
                 if S.month_from_text(h.get_text())]
        ms = sorted(m for m in (S.month_from_text(r[0]) for r in trs[1:] if r) if m)
        out[key] = {"table_rows": len(trs), "from": str(ms[0]) if ms else None, "to": str(ms[-1]) if ms else None, "header": trs[0] if trs else None,
                    "sample": trs[1] if len(trs) > 1 else None,
                    "month_headings": len(heads), "first_heading": heads[0] if heads else None,
                    "last_heading": heads[-1] if heads else None}
    pdfs = links(S.BSO + "drug-tariff-2/dt-archive-2/", r"DT_Full.*\.pdf")
    out["tariff_pdfs"] = {"files": len(pdfs), "first": pdfs[-1][0] if pdfs else None, "last": pdfs[0][0] if pdfs else None}
    return out


def sps():
    b = get("https://www.sps.nhs.uk/home/tools/medicines-supply-tool/")
    title = BeautifulSoup(b, "lxml").title.string.strip()
    return {"url": "https://www.sps.nhs.uk/home/tools/medicines-supply-tool/", "page_title": title,
            "login_required": "Log In" in title}


def main():
    audit: dict = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    for name, fn in [("cpe_archive_xlsx", cpe_xlsx), ("cpe_archive_html", cpe_html), ("tariff_part_viiia", tariff),
                     ("category_m_prices", catm), ("epd", epd), ("pca", pca), ("bnf_snomed_mapping", mapping),
                     ("mhra_products", mhra), ("ssp", ssp), ("dhsc_supply_statistics", dhsc_stats),
                     ("openfda_shortages", openfda), ("ema_shortages", ema), ("ni_bso", ni), ("sps_supply_tool", sps)]:
        _try(name, fn, audit)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(audit, indent=1, default=str))
    tmp.replace(OUT)


if __name__ == "__main__":
    main()
