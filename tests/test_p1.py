from datetime import date

from concession_watch import fetch
from concession_watch.sources import month_from_text


def test_month_from_text():
    assert month_from_text("November 2026 (CSV:404KB)") == date(2026, 11, 1)
    assert month_from_text("Part%20VIIIA%20Sept%2020.xlsx") == date(2020, 9, 1)
    assert month_from_text("drug-tariff-part-viiia-december-2015.xlsx") == date(2015, 12, 1)
    assert month_from_text("Part_VIIIA_May_2015.xlsx") == date(2015, 5, 1)
    assert month_from_text("Oct-26") == date(2026, 10, 1)
    assert month_from_text("no date here") is None


def test_one_request_per_second_per_host():
    """Project rule: at most 1 request/second per host, whatever the repo default is."""
    slept, now = [], [0.0]
    c = fetch.PoliteClient(sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)),
                           clock=lambda: now[0])
    c._throttle("example.org")
    c._throttle("example.org")
    c._throttle("other.org")
    assert slept == [1.0]
