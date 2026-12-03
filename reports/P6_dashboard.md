# Phase 6 report: dashboard and drafts

Run of 17 Nov 2026 (run 2).

## What was built
- `site/templates/index.html.j2` + `src/p6_site.py` → `site/index.html` (124 KB, one file; ECharts 5.5.0 from cdnjs, fonts from Google Fonts, everything else inline).
- Published as a private artifact: https://claude.ai/artifact/7dk1aXUvJ2qs4KtHjU2T2w
- Page contents: banner ("Independent student research using public data. Not clinical or purchasing advice."), as-of date, four summary figures, the November 2026 watchlist (top 50 packs not yet on concession, name filter), a pack view with Tariff price and concession price by month since Oct 2019, back-test (hits per month, method table, calibration, two warning-sign tables), cost by financial year and by month, method and sources.
- `src/update.py`: monthly refresh runner (tariff → concessions → volume → panel → features → cost → published scores → watchlist → findings → site → tests). Stops at the first failing step. Never rescored the holdout, never publishes.
- `tests/test_p6.py`: banner and date present, no flagged product in the page, watchlist holds only packs not on concession, no external hosts beyond the allowed ones.
- Drafts appended to the findings Doc: three LinkedIn posts, a one-page competition pitch, a one-page outreach note. None names a product. Nothing posted or sent.

## Measured
- 50 watchlist rows, 50 pack histories, 22 back-test months. Top-20 hits per held-out month range from 1 to 7 of 20.
- Rendered at 1200 px (light) and 400 px (dark): no script errors, no sideways scroll.
- 20 tests pass.

## Open issues
- `update.py` was run today only from the `findings` step on. The three fetch steps were not re-run because CPE returned HTTP 403; the code for them is unchanged from run 1, where it worked.
- The artifact is not republished automatically after a refresh; that is a manual step by design.
- The pack view covers the 50 listed packs only.
- Dates on chart axes are in YYYY-MM form.

## Exit check: passed
Static single page in `shortage_watch/site/` with every element the spec lists; private artifact link recorded; `src/update.py` present; drafts in the findings Doc.
