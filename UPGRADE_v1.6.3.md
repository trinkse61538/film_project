# FilmOS v1.6.3 — Mobile Executive & Pre-release Observations

**Base:** v1.6.2 (source checkout, not the version in an older deployed database JSON). This is a presentation-only update; no new source permission, no change to BOV parser, Google Sheets, scheduler, Cloudflare secrets, Worker or chatbot. No hardcoded revenue.

## Changes

- The Overview previously excluded all observations dated before the VN release day. It now shows the newest valid pre-release observation if no valid post-release observation exists, with a separate label. Such observations may be advance sales, previews, or an unresolved source period; they are not asserted to be presales. The verification note is shown if unknown or unverified.
- Example: 142.26 million VND on 10 Dec 2026 for Phi Vụ Bông Tuyết Vàng (scheduled release 11 Dec 2026) is visible with its real observation date and source if present in the DB. Once a post-release observation arrives, it takes precedence. The earlier history is preserved. Upcoming films with a valid pre-release observation display that amount separately. No pre-release amount is included in Overview's post-release KPI or top rankings; Market Intelligence already filters observations by release date. Historical tables and export retain the original observations.
- An input record dated in the future is not displayed. The model can select a valid older history record instead of a future latest row. Invalid URL/amount, non-VN scope or non-total period in history are excluded.
- Mobile layout (<=850px): compact sticky menu header, accessible menu toggle and auto-close, cards for recent films, two-column KPI grid, one-column sections, responsive filters, local horizontal scrolling for detailed tables, improved profile modal and Market Intelligence controls. Desktop keeps the original table layout.
- Version and asset query strings bumped to 1.6.3; workflow runs a new regression test. No changes to existing scheduler modes.

## Install

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.6.3.zip
cd filmos_patch_v1.6.3
bash install.sh
```

Installer checks exact integration anchors, runs both Executive tests against the actual checkout's table helper before writing, and creates a backup beside the repo. For a different checkout: `bash install.sh /path/to/film_project`. Requires Python 3 and Node. If source has advanced beyond 1.6.2, installer stops rather than overwriting. Do not reinstall over an already upgraded 1.6.3 checkout.

```sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && \
node --check docs/app.js && \
node tests/test_executive_155.js && \
node tests/test_executive_163.js && \
node tests/test_market_160.js && \
node tests/test_live_health_162.js && \
node tests/test_scheduler_162.mjs && \
node tests/test_analyst_152.mjs && \
git diff --check
```

Only after successful tests:

```sh
git add docs/executive.js docs/index.html docs/mobile.css docs/mobile.js \
  export_json.py .github/workflows/film.yml tests/test_executive_163.js UPGRADE_v1.6.3.md
git commit -m "FilmOS v1.6.3 - Mobile executive and pre-release observations"
git push origin main
```

After deploy, reload the website. If the exported database still reports an older version, run `export_analysis` on main in GitHub Actions (read-only Sheets export plus Pages deploy). Do not reset/rotate any secret or re-deploy the scheduler. A fresh export requires existing GOOGLE_SERVICE_ACCOUNT_JSON and PUBLIC_DATA_ALLOWED. If a revenue crawl is degraded, the separate live data check can be red even though Pages deploy succeeded; this patch does not recover missing source data such as Mẹ Mìn by itself.

## Verification

19 new and 27 previous Executive assertions pass locally using the reconstructed 1.6.2 Executive module and the relevant table helper source excerpts. Chromium fixture checks at widths 320, 375, 390, 430, 768, 1440 px verified no document horizontal overflow on Overview, mobile menu open/close, and scrollable representative history table. The fixture uses sample records and the existing CSS recreated from GitHub; not a live production site or full app integration test. Safari/iOS physical-device testing and full repository tests remain to be performed. Installer independently runs both Executive tests against the checkout before applying changes.
