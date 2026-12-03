"""Source readers shared by the Phase 1 audit and the Phase 2 panel build.

Every function fetches through the polite cached client and returns plain Python / polars
objects. Nothing here fills a missing value: absent data stays absent.
"""
from __future__ import annotations

import io
import json
import re
from datetime import date
from urllib.parse import quote, unquote

import polars as pl
from bs4 import BeautifulSoup

from .fetch import get
from .probe import links

CPE_ARCHIVE = "https://cpe.org.uk/funding-and-reimbursement/reimbursement/price-concessions/archive/"
NHSBSA_DT = "https://www.nhsbsa.nhs.uk/pharmacies-gp-practices-and-appliance-contractors/drug-tariff/"
PART_VIII = NHSBSA_DT + "drug-tariff-part-viii"
CKAN = "https://opendata.nhsbsa.net/api/3/action/"
SSP = "https://www.nhsbsa.nhs.uk/pharmacies-gp-practices-and-appliance-contractors/serious-shortage-protocols-ssps"
BSO = ("https://bso.hscni.net/directorates/operations/family-practitioner-services/pharmacy/"
       "contractor-information/drug-tariff-and-related-materials/")
WAYBACK_CDX = ("https://web.archive.org/cdx/search/cdx?url=nhsbsa.nhs.uk/sites/default/files/&matchType=prefix"
               "&filter=urlkey:.*viiia.*&collapse=urlkey&limit=400&output=json&fl=original,timestamp")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MONTH_RX = re.compile(
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s_%20-]*((?:20)?\d{2})(?!\d)", re.I)


def month_from_text(text: str) -> date | None:
    """First 'Month YYYY' / 'Mon YY' in a link text or file name; None if absent."""
    m = _MONTH_RX.search(unquote(text))
    if not m:
        return None
    y = int(m.group(2))
    return date(y + 2000 if y < 100 else y, MONTHS[m.group(1).lower()], 1)


# ---- concessions (CPE) -------------------------------------------------------------------
def cpe_archive_xlsx_url() -> str:
    found = [u for _, u in links(CPE_ARCHIVE, r"archive.*\.xlsx") if u.lower().endswith(".xlsx")]
    if not found:
        raise RuntimeError("CPE archive spreadsheet link not found")
    return found[0]


def cpe_archive_xlsx() -> pl.DataFrame:
    df = pl.read_excel(io.BytesIO(get(cpe_archive_xlsx_url())))
    df = df.select(df.columns[:5])
    df.columns = ["month", "drug", "pack_size", "concession_price_gbp", "vmpp"]
    return df


def cpe_archive_html() -> pl.DataFrame:
    """Every monthly table on the archive page (name, pack size, price; no codes).

    2020 onwards each month is its own toggle; before that a year toggle holds twelve
    tables, each labelled by the nearest preceding 'Month YYYY' text."""
    soup = BeautifulSoup(get(CPE_ARCHIVE), "lxml")
    label = re.compile(r"^\s*(January|February|March|April|May|June|July|August|September|October|"
                       r"November|December)\s+20\d\d\b", re.I)
    rows = []
    for box in soup.find_all("div", class_="toggle_container"):
        for table in box.find_all("table"):
            lab = table.find_previous(string=label)
            month = month_from_text(str(lab)) if lab else None
            if month is None:
                continue
            for tr in table.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
                if len(cells) < 3 or cells[0].lower().startswith("drug") or not cells[0]:
                    continue
                rows.append({"month": month, "drug": cells[0], "pack_size_raw": cells[1],
                             "price_raw": cells[2]})
    return pl.DataFrame(rows)


# ---- Drug Tariff Part VIIIA (NHSBSA) -----------------------------------------------------
def tariff_files() -> list[dict]:
    """Monthly Part VIIIA data files: those linked today plus older NHSBSA originals whose
    addresses are known from the Internet Archive index (fetched from NHSBSA itself)."""
    out: dict[tuple[date, str], dict] = {}
    for text, url in links(PART_VIII, r"/sites/default/files/.*VIIIA"):
        ext = url.rsplit(".", 1)[-1].lower()
        m = month_from_text(text) or month_from_text(url.rsplit("/", 1)[-1])
        if ext in ("csv", "xlsx", "xls") and m:
            out[(m, ext)] = {"month": m, "ext": ext, "url": url, "via": "nhsbsa_page"}
    try:
        cdx = json.loads(get(WAYBACK_CDX))[1:]
    except Exception:
        cdx = []
    for url, _ts in cdx:
        ext = url.rsplit(".", 1)[-1].lower()
        m = month_from_text(url.rsplit("/", 1)[-1])
        if ext in ("csv", "xlsx", "xls") and m and (m, ext) not in out and re.search("viiia", url, re.I):
            url = url.replace(" ", "%20").replace("http://", "https://")
            out[(m, ext)] = {"month": m, "ext": ext, "url": url, "via": "wayback_index"}
    return sorted(out.values(), key=lambda r: (r["month"], r["ext"]))


def read_tariff(url: str) -> pl.DataFrame:
    """One monthly Part VIIIA file -> medicine, pack_size, unit, vmp (if given), vmpp,
    category, price_pence."""
    body = get(url)
    if url.lower().endswith(".csv"):
        raw = pl.read_csv(io.BytesIO(body), has_header=False, infer_schema_length=0,
                          encoding="latin1", truncate_ragged_lines=True)
    else:
        raw = pl.read_excel(io.BytesIO(body), has_header=False, infer_schema_length=0)
    grid = raw.rows()
    h = next(i for i, r in enumerate(grid) if r and str(r[0] or "").strip().lower() == "medicine")
    head = [str(c or "").strip().lower() for c in grid[h]]

    def col(*names):
        for i, c in enumerate(head):
            if any(n in c for n in names):
                return i
        return None

    i_pack, i_vmp, i_vmpp = col("pack"), col("vmp snomed"), col("vmpp snomed")
    i_cat, i_price = col("category"), col("basic price")
    rows = []
    for r in grid[h + 1:]:
        if not r or not r[0] or r[i_vmpp] in (None, ""):
            continue
        rows.append({"medicine": str(r[0]).strip(), "pack_size": str(r[i_pack]).strip(),
                     "unit": str(r[i_pack + 1] or "").strip(),
                     "vmp": str(r[i_vmp]).strip() if i_vmp is not None else None,
                     "vmpp": str(r[i_vmpp]).strip(),
                     "category": str(r[i_cat]).strip(), "price_pence": str(r[i_price]).strip()})
    return pl.DataFrame(rows, schema={k: pl.String for k in (
        "medicine", "pack_size", "unit", "vmp", "vmpp", "category", "price_pence")})


def catm_files() -> list[dict]:
    out = []
    for text, url in links(PART_VIII, r"/sites/default/files/.*Cat"):
        m = month_from_text(text) or month_from_text(url.rsplit("/", 1)[-1])
        if m and url.lower().rsplit(".", 1)[-1] in ("csv", "xlsx", "xls"):
            out.append({"month": m, "url": url, "ext": url.rsplit(".", 1)[-1].lower()})
    return sorted(out, key=lambda r: (r["month"], r["ext"]))


# ---- NHSBSA open data (CKAN datastore SQL) -----------------------------------------------
def ckan_resources(dataset: str) -> list[dict]:
    return json.loads(get(CKAN + "package_show?id=" + dataset, max_age_s=86400))["result"]["resources"]


def ckan_sql(resource: str, sql: str) -> list[dict]:
    r = json.loads(get(CKAN + f"datastore_search_sql?resource_id={resource}&sql=" + quote(sql)))["result"]
    if "result" not in r:  # over 32,000 rows: the API returns a download link instead
        raise RuntimeError(f"{resource}: result too large for inline return ({r.get('warning')})")
    return r["result"]["records"]


def epd_national(yyyymm: int) -> list[dict]:
    """National monthly totals by BNF presentation from the English Prescribing Dataset."""
    t = f"EPD_{yyyymm}"
    return ckan_sql(t, "SELECT BNF_CODE,SUM(ITEMS) AS ITEMS,SUM(TOTAL_QUANTITY) AS QTY,SUM(NIC) AS NIC,"
                       f"SUM(ACTUAL_COST) AS ACTUAL_COST FROM `{t}` GROUP BY BNF_CODE")


def pca_national(yyyymm: int) -> list[dict]:
    """National monthly totals by BNF presentation from Prescription Cost Analysis."""
    t = f"PCA_{yyyymm}"
    return ckan_sql(t, "SELECT BNF_PRESENTATION_CODE,SUM(ITEMS) AS ITEMS,SUM(TOTAL_QUANTITY) AS QTY,"
                       f"SUM(NIC) AS NIC FROM `{t}` GROUP BY BNF_PRESENTATION_CODE")


def bnf_snomed_mapping() -> pl.DataFrame:
    res = sorted(ckan_resources("bnf-snomed-mapping"), key=lambda r: r["name"])[-1]
    df = pl.read_csv(io.BytesIO(get(res["url"])), infer_schema_length=0)
    return df.with_columns(pl.lit(res["name"]).alias("snapshot"))


# ---- shortage signals --------------------------------------------------------------------
def ssp_table() -> pl.DataFrame:
    soup = BeautifulSoup(get(SSP, max_age_s=86400), "lxml")
    rows = []
    for table in soup.find_all("table"):
        for tr in table.find_all("tr")[1:]:
            c = [x.get_text(" ", strip=True).replace("\xa0", " ") for x in tr.find_all(["td", "th"])]
            if len(c) >= 2 and c[0].upper().startswith("SSP"):
                rows.append({"ssp": c[0], "dates_raw": c[1]})
    return pl.DataFrame(rows)
