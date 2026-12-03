"""Phase 6: the built dashboard carries its banner and date, and names no flagged product."""
import json
from pathlib import Path

import pytest

from concession_watch import takeda

SW = Path(__file__).resolve().parent.parent
SITE = SW / "site" / "index.html"
BANNER = "Independent student research using public data. Not clinical or purchasing advice."


@pytest.fixture(scope="module")
def html():
    if not SITE.exists():
        pytest.skip("site not built")
    return SITE.read_text()


def test_banner_and_as_of(html):
    assert BANNER in html
    assert "data as of" in html.lower()


def test_site_has_no_flagged_product(html):
    assert takeda.leaks_in_text(html) == []


def test_watchlist_only_packs_not_on_concession():
    w = json.loads((SW / "data" / "audit" / "p5_watchlist.json").read_text())
    assert len(w["top20_new"]) == 20
    assert all(r["conc_t"] == 0 for r in w["top50_new"])
    scores = [r["score"] for r in w["top50_new"]]
    assert scores == sorted(scores, reverse=True)
    takeda.assert_no_leak([r["name"] for r in w["top50_new"]])


def test_no_external_hosts_beyond_allowlist(html):
    import re
    hosts = set(re.findall(r'(?:src|href)="https://([^/"]+)', html))
    scripts_css = {h for h in hosts if h in ("cdnjs.cloudflare.com", "fonts.googleapis.com")}
    links = hosts - scripts_css
    assert links <= {"cpe.org.uk", "www.nhsbsa.nhs.uk", "opendata.nhsbsa.net", "www.gov.uk"}
