"""Concession Watch HTTP access: the repo's cached client, at most 1 request/second per host
(slower where a site's robots.txt asks for it: cpe.org.uk sets Crawl-delay: 10).

Raw bodies are cached under data/raw/http/ (gitignored). Never used to get
round bot protection: a challenge page is recorded as a blocked source, not retried.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

SW = Path(__file__).resolve().parent.parent   # repo root
ROOT = SW

from .common.http import CachedClient, HttpError

RAW = SW / "data" / "raw"
UA = "ConcessionWatch student research (public data, educational project)"
MAX_RATE = 1.0  # requests per second, per host (docs/DESIGN.md section 2)
HOST_GAP = {"cpe.org.uk": 10.0}  # seconds between requests where robots.txt sets a Crawl-delay


class PoliteClient(CachedClient):
    def __init__(self, **kw):
        super().__init__(cache_dir=RAW / "http", **kw)

    def _throttle(self, host: str) -> None:
        gap = max(1.0 / MAX_RATE, HOST_GAP.get(host.removeprefix("www."), 0.0))
        now = self._clock()
        wait = self._last.get(host, -1e9) + gap - now
        if wait > 0:
            self._sleep(wait)
            now = self._clock()
        self._last[host] = now

    def _headers(self, host: str) -> dict[str, str]:
        return {"User-Agent": UA}


_client: PoliteClient | None = None


def client() -> PoliteClient:
    global _client
    if _client is None:
        _client = PoliteClient()
    return _client


CURL_HOSTS = {"cpe.org.uk"}  # see DECISIONS.md, 24 Nov 2026
_curl_last: dict[str, float] = {}


def _curl_get(url: str, max_age_s: float | None = None) -> bytes:
    """Plain curl with the project's own User-Agent, cached, spaced by HOST_GAP.

    cpe.org.uk answers this with 200 and the Python client with 403. robots.txt allows
    crawling ("Disallow:" empty, Crawl-delay: 10). No browser is imitated and no challenge
    page is answered: anything but a 200 is raised as HttpError and left alone."""
    import hashlib
    import subprocess
    import time

    h = urlsplit(url).netloc.removeprefix("www.")
    d = RAW / "http_curl" / h
    d.mkdir(parents=True, exist_ok=True)
    f = d / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".body")
    if f.exists() and (max_age_s is None or time.time() - f.stat().st_mtime < max_age_s):
        return f.read_bytes()
    wait = _curl_last.get(h, 0) + max(1.0 / MAX_RATE, HOST_GAP.get(h, 0.0)) - time.time()
    if wait > 0:
        time.sleep(wait)
    tmp = f.with_suffix(".tmp")
    r = subprocess.run(["curl", "-s", "-m", "90", "-A", UA, "-o", str(tmp), "-w", "%{http_code}", url],
                       capture_output=True, text=True)
    _curl_last[h] = time.time()
    code = int(r.stdout.strip() or 0)
    if code != 200:
        tmp.unlink(missing_ok=True)
        raise HttpError(code, url)
    tmp.replace(f)
    return f.read_bytes()


def get(url: str, **kw) -> bytes:
    if urlsplit(url).netloc.removeprefix("www.") in CURL_HOSTS:
        return _curl_get(url, kw.get("max_age_s"))
    return client().get(url, **kw)


def host(url: str) -> str:
    return urlsplit(url).netloc

__all__ = ["client", "get", "host", "HttpError", "RAW", "SW", "ROOT"]
