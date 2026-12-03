"""Monthly refresh: re-pull the public sources, rebuild the panel, rescore the latest month, rebuild the site.

Run in the first days of a month, once the previous month's final concession list is in the
CPE archive and the new month's Drug Tariff is on the NHSBSA site:

    uv run python -m concession_watch.update            # everything
    uv run python -m concession_watch.update --from features   # skip the fetching steps
    uv run python -m concession_watch.update --list

It never rescores the held-out back-tests (p3_model and p8_model holdout refuse to run twice) and never
publishes anything: it only writes files in this repo. Publishing the rebuilt
site/index.html to the private artifact is a separate, manual step.
A step that fails stops the run, so a blocked source (for example HTTP 403 from CPE) leaves the
previous outputs in place; it is not retried by other routes.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time

from .fetch import ROOT

STEPS = [  # (name, module, needs network)
    ("tariff", "p2_tariff", True),
    ("concessions", "p2_concessions", True),
    ("volume", "p2_volume", True),
    ("panel", "p2_panel", False),
    ("signals_news", "p8_signals news", True),   # CPE news listing: slow (one request per 10 s)
    ("signals_rest", "p8_signals rest", True),   # SSPs, DHSC statistics (needs odfpy), openFDA, EMA
    ("features", "p3_features", False),
    ("features_v2", "p8_features", False),
    ("cost", "p3_cost", False),
    ("published_scores", "p4_fixes", False),
    ("watchlist", "p5_watchlist", True),   # reads the CPE current-month page if reachable; fine if not
    ("findings", "p5_findings", False),
    ("findings_v2", "p8_findings", False),
    ("proxy", "p8_proxy", False),
    ("site", "p6_site", False),
]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="start", default=STEPS[0][0], choices=[s[0] for s in STEPS])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--skip-tests", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        for n, m, net in STEPS:
            print(f"{n:17} concession_watch.{m}{'  (network)' if net else ''}")
        return 0
    names = [s[0] for s in STEPS]
    for n, m, _ in STEPS[names.index(a.start):]:
        t0 = time.time()
        r = subprocess.run([sys.executable, "-m", f"concession_watch.{m.split()[0]}", *m.split()[1:]], cwd=ROOT)
        print(f"[update] {n}: {'ok' if r.returncode == 0 else 'FAILED'} in {time.time() - t0:.0f}s", flush=True)
        if r.returncode != 0:
            print(f"[update] stopped at '{n}'. Earlier outputs are unchanged from this step on; fix and rerun with --from {n}")
            return 1
    if not a.skip_tests:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=ROOT)
        if r.returncode != 0:
            print("[update] tests failed: do not publish the rebuilt site")
            return 1
    print("[update] done. Review site/index.html, then publish it to the private artifact by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
