# FilmOS v1.5.5 — Executive Dashboard

Base: v1.5.4, 240 films with VN gross as reported 10 Dec 2026. This is a presentation-only release; no revenue seed expansion, API, Sheets schema, crawling schedule, source approval, Worker or chatbot changes. Target 300 remains an internal quality metric under the collapsed Dữ liệu & phân tích chi tiết menu, not an executive KPI.

## Install (Mac)

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.5.5.zip
cd filmos_patch_v1.5.5
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests
node --check docs/app.js
node tests/test_executive_155.js
node tests/test_analyst_152.mjs
```

For a different checkout, `bash install.sh /path/to/film_project`. The installer expects the exact v1.5.4 integration anchors, validates the transformed JS and new tests against your local source before writing, and creates a backup beside the checkout. If an anchor is missing or version differs, it stops without modifying files. Node.js and Python 3 must be installed. It is a one-time patch (re-running on v1.5.5 stops). No automatic commit/push.

Only after tests pass:

```sh
git add docs/app.js docs/index.html docs/executive.js docs/executive.css export_json.py tests/test_executive_155.js .github/workflows/film.yml UPGRADE_v1.5.5.md
git commit -m "FilmOS v1.5.5 - Executive dashboard"
git push origin main
```

Push triggers the existing sync workflow. If you need an additional dashboard-only re-export, use existing `export_analysis` mode; no need to run historical_mining/import for this patch. Workflow still requires the existing Sheets and public export configuration. Do not run preview mode for production, because the committed data JSON is a placeholder.

## Executive dashboard

- Default 30 calendar days in Vietnam time, switch to 60 or 90. Recent releases are based on explicit VN release dates, not import timestamps. Exclude known short/TV or non-theatrical formats; unknown formats are retained as candidates, not verified theatrical runs.
- Four metrics: number of recent releases recorded, cumulative gross of the subset with data, top-grossing recent title, dated upcoming releases within 60 days. Sum is not gross earned during the period, and not total market. No missing amounts treated as zero. Current-year top five uses VN release dates and available cumulative gross with observation date/source; it is not a market-wide ranking.
- Show at most eight recent releases, six upcoming titles, five year leaders, and four market news items published in last 30 days. Explicit dates only; project dates are provisional. Source publisher and date visible; film details open existing dialog. Future/invalid dates excluded from recent releases, and incomplete dates are not fabricated. Calendar does not claim films are currently screening.
- Primary navigation prioritizes box office, revenue history, upcoming slate, film catalogue and news; technical detail tabs remain under collapsible Dữ liệu & phân tích chi tiết. Existing source and historical information remain available. Box office defaults to current VN release year when available; select all years for historical view. Film catalogue sorts by release date with year fallback.
- Revenue history defaults to release chronology (fallback year; then observation date). Select Mốc doanh thu gần nhất for source observation chronology or Mới nhập dữ liệu for original ingestion chronology. Compact default shows film, release year, VN release date, gross, observation date, and source; enable Chi tiết dữ liệu to see ingestion time, verification, scope, and group change fields. Expand each grouped row for original snapshots; CSV includes all original detail columns plus VN release date regardless of visual toggle.

## Validation and limits

27 assertions on synthetic data cover window boundaries, calendar timezone, missing gross, old imports, upcoming deduplication, unsafe links and empty states. Original v1.5.4 integration anchors were checked against the GitHub repository; local checks use a fixture and copied relevant table helpers. The full repo could not be cloned in this environment (no network in the build container), so actual transformed source and full test suite are checked by the installer and your checkout, not claimed to have run here. No production deployment, live Sheets modification, or new revenue claims. After deployment verify top 30-day cohort, current-year rank, history sort/toggle, and mobile navigation on your live data.
