# Advanced SQL and analytics engineering · 2026-12-20

## Reproduce the interview

Use the [workbench](https://arslanmit.github.io/data-engineering-studio/analytics.html) or local /analytics. Start with purchase ranking and discuss ties. In the session exercise, explain why the first event needs a boundary. Switch to Presenter view to walk through the code. Start a three-minute challenge for a fresh starter without hints. A matching result demonstrates agreement on this dataset only. The public answer key is available for practice. It cannot certify query quality or serve as a private exam.

For optimization, compare both February purchase plans using EXPLAIN ANALYZE. Both produce 71 purchases and 34,529 cents. Look for scan filters before discussing speed. The measured time covers the browser query and result transfer after setup. Each run has a fresh worker, a 30-second deadline and a 1,000-row output limit. Use one SELECT or WITH statement. The lab sends no visitor SQL to the Studio server.

## Local evidence

- All 11 DuckDB-Wasm reference results matched native DuckDB on 64 synthetic players and 2,682 events. The 671 sessions account for every event. The first-session funnel yielded 64 → 64 → 52 → 13. DAU, WAU and MAU were 15, 56 and 63 at the exercise cutoff.
- The monetization exercise measures observed 14-day revenue per signup. The A/B exercise reports descriptive conversion. Neither predicts a lifetime outcome or establishes causality.
- Chromium exercised both local and static delivery, EXPLAIN ANALYZE, challenge expiry, hints, Presenter view and widths 320, 390, 768 and 1366. Eight static smoke tests passed. The local Python suite ran 109 tests with three Docker-only checks skipped.
- [dbt evidence and lineage](../../analytics_dbt/README.md) records four temporary DuckDB builds, including profile corrections and replay. The model explorer displays the project source and a teaching scenario. It does not execute dbt on Pages.

After the README setup, install requirements-ci.txt and Playwright Chromium. Run from the repository root.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m unittest discover -s tests -p site_smoke.py -v
.venv/bin/python -m unittest discover -s tests -p browser_smoke.py -k analytics -v
bash analytics_dbt/check.sh
```

Check the [release workflow](https://github.com/arslanmit/data-engineering-studio/actions/workflows/ci.yml) for per-commit publication status.
