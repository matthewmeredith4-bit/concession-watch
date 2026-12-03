"""Cached, rate-limited HTTP client.

- Every response body is cached on disk under data/raw/http/<host>/ (gitignored).
- Per-host minimum spacing between requests (SEC hosts: 8 requests/second).
- SEC hosts need a declared User-Agent "FDA-Decision-Edge research <contact>". The
  contact is read at runtime from the SEC_CONTACT environment variable, else from the
  one-line file config/sec_contact.txt. It is never hard-coded. If neither is
  available, SEC requests raise SecContactMissing and callers use the SPEC fallbacks.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx

from .io import atomic_write_bytes, atomic_write_json, utcnow
from .paths import CONFIG, RAW

DEFAULT_UA = "FDA-Decision-Edge research (educational project)"
SEC_HOSTS = ("sec.gov",)
# requests per second
RATE_LIMITS = {"sec.gov": 8.0, "api.fda.gov": 3.0, "clinicaltrials.gov": 3.0}
DEFAULT_RATE = 4.0
RETRY_STATUS = {429, 500, 502, 503, 504}


class SecContactMissing(RuntimeError):
    pass


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str):
        super().__init__(f"HTTP {status} for {url}")
        self.status = status
        self.url = url


def _site(host: str) -> str:
    for known in RATE_LIMITS:
        if host == known or host.endswith("." + known):
            return known
    return host


def sec_user_agent() -> str:
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if not contact:
        f = CONFIG / "sec_contact.txt"
        if f.exists():
            contact = f.read_text().strip().splitlines()[0].strip() if f.read_text().strip() else ""
    if not contact:
        raise SecContactMissing("no SEC contact: set SEC_CONTACT or add config/sec_contact.txt")
    return f"FDA-Decision-Edge research {contact}"


def full_url(url: str, params: dict | None = None) -> str:
    if params:
        url = url + ("&" if "?" in url else "?") + urlencode(sorted(params.items()))
    return url


def _global_sec_slot(rate: float = 7.0) -> None:
    """Cross-process schedule for SEC hosts: every process on this machine takes its next
    request slot from one lock file, so parallel tools together stay under SEC's cap of 8/s."""
    import fcntl

    RAW.mkdir(parents=True, exist_ok=True)
    with open(RAW / ".sec_rate", "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            nxt = float(f.read().strip() or 0)
        except ValueError:
            nxt = 0.0
        now = time.time()
        slot = max(now, nxt)
        f.seek(0)
        f.truncate()
        f.write(repr(slot + 1.0 / rate))
        f.flush()
        fcntl.flock(f, fcntl.LOCK_UN)
    if slot > now:
        time.sleep(slot - now)


class CachedClient:
    def __init__(self, cache_dir: Path | None = None, transport: httpx.BaseTransport | None = None,
                 max_retries: int = 4, sleep=time.sleep, clock=time.monotonic,
                 rate_limits: dict[str, float] | None = None):
        self.cache_dir = cache_dir or (RAW / "http")
        self._client = httpx.Client(transport=transport, timeout=httpx.Timeout(60.0, connect=20.0),
                                    follow_redirects=True)
        self.max_retries = max_retries
        self._sleep = sleep
        self._clock = clock
        self._last: dict[str, float] = {}
        self.rate_limits = {**RATE_LIMITS, **(rate_limits or {})}
        self._live = transport is None
        self.stats = {"hits": 0, "misses": 0, "requests": 0}

    # -- cache ---------------------------------------------------------------
    def _paths(self, url: str) -> tuple[Path, Path]:
        host = urlsplit(url).netloc
        key = hashlib.sha256(url.encode()).hexdigest()
        d = self.cache_dir / host / key[:2]
        return d / f"{key}.body", d / f"{key}.json"

    # -- rate limit ----------------------------------------------------------
    def _throttle(self, host: str) -> None:
        site = _site(host)
        gap = 1.0 / self.rate_limits.get(site, DEFAULT_RATE)
        now = self._clock()
        wait = self._last.get(site, -1e9) + gap - now
        if wait > 0:
            self._sleep(wait)
            now = self._clock()
        self._last[site] = now
        if self._live and site == "sec.gov":
            _global_sec_slot()

    def _headers(self, host: str) -> dict[str, str]:
        if any(host == h or host.endswith("." + h) for h in SEC_HOSTS):
            return {"User-Agent": sec_user_agent(), "Accept-Encoding": "gzip, deflate"}
        return {"User-Agent": DEFAULT_UA}

    # -- public --------------------------------------------------------------
    def get(self, url: str, params: dict | None = None, max_age_s: float | None = None,
            cache_404: bool = True) -> bytes:
        """GET with disk cache. `max_age_s=None` means cached forever; 0 forces a refresh."""
        url = full_url(url, params)
        body_p, meta_p = self._paths(url)
        if body_p.exists() and meta_p.exists():
            meta = json.loads(meta_p.read_text())
            fresh = max_age_s is None or (time.time() - meta["fetched_epoch"]) < max_age_s
            if fresh:
                self.stats["hits"] += 1
                if meta["status"] == 404:
                    raise HttpError(404, url)
                return body_p.read_bytes()
        self.stats["misses"] += 1
        host = urlsplit(url).netloc
        headers = self._headers(host)
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle(host)
            self.stats["requests"] += 1
            try:
                r = self._client.get(url, headers=headers)
            except httpx.TransportError as e:
                last_exc = e
                self._sleep(min(30.0, 2.0 ** attempt))
                continue
            if r.status_code in RETRY_STATUS:
                last_exc = HttpError(r.status_code, url)
                retry_after = r.headers.get("retry-after", "")
                self._sleep(float(retry_after) if retry_after.isdigit() else min(60.0, 2.0 ** (attempt + 1)))
                continue
            if r.status_code == 200 or (r.status_code == 404 and cache_404):
                atomic_write_bytes(body_p, r.content)
                atomic_write_json(meta_p, {"url": url, "status": r.status_code, "fetched_at": utcnow(),
                                           "fetched_epoch": time.time(), "bytes": len(r.content),
                                           "content_type": r.headers.get("content-type")})
            if r.status_code != 200:
                raise HttpError(r.status_code, url)
            return r.content
        raise last_exc or RuntimeError(f"failed: {url}")

    def get_json(self, url: str, params: dict | None = None, **kw):
        return json.loads(self.get(url, params, **kw))

    def close(self) -> None:
        self._client.close()


def prefetch(urls: list[str], rate: float = 7.0, threads: int = 12, max_age_s: float | None = None) -> dict:
    """Warm the disk cache for many URLs of one site with worker threads that share a single
    request schedule, so the total stays at or below `rate` requests per second (SEC cap: 8).
    Callers then read the same URLs through an ordinary CachedClient at cache speed."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    lock, nxt, local = threading.Lock(), [0.0], threading.local()
    stats = {"urls": len(urls), "errors": 0}

    def throttle(host):
        if _site(host) == "sec.gov":  # one machine-wide schedule, shared with every other process
            _global_sec_slot(rate)
            return
        with lock:
            now = time.monotonic()
            slot = max(now, nxt[0])
            nxt[0] = slot + 1.0 / rate
        if slot > now:
            time.sleep(slot - now)

    def one(u):
        if not hasattr(local, "c"):
            local.c = CachedClient()
            local.c._throttle = throttle
        try:
            local.c.get(u, max_age_s=max_age_s)
        except Exception:  # noqa: BLE001  (errors are counted; the sequential reader handles them)
            with lock:
                stats["errors"] += 1

    with ThreadPoolExecutor(threads) as ex:
        list(ex.map(one, list(dict.fromkeys(urls))))
    return stats
