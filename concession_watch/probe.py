"""Small probing helpers for the Phase 1 source audit (full link dumps go to logs/)."""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .fetch import SW, get


def links(url: str, pattern: str = ".") -> list[tuple[str, str]]:
    soup = BeautifulSoup(get(url), "lxml")
    out, seen = [], set()
    rx = re.compile(pattern, re.I)
    for a in soup.find_all("a", href=True):
        href = urljoin(url, a["href"])
        text = a.get_text(" ", strip=True)
        if href in seen or not rx.search(href + " " + text):
            continue
        seen.add(href)
        out.append((text, href))
    return out


def dump(name: str, rows) -> None:
    d = SW / "logs"
    d.mkdir(exist_ok=True)
    (d / name).write_text("\n".join("\t".join(map(str, r)) for r in rows))
