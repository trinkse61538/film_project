# FilmOS v1.6.0 — Competitive & Market Intelligence

Base: v1.5.5 (Executive Dashboard). This is a presentation and analytics upgrade, not a revenue import. It reads the existing public JSON only. No schema, Sheet, crawler schedule, Worker, chatbot, secret, or source permission changes. Target 300 remains in Chất lượng; the Executive dashboard is unchanged except for a link to the new Market Intelligence tab.

## Install on Mac

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.0.zip
cd filmos_patch_v1.6.0
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests
node --check docs/app.js
node tests/test_executive_155.js
node tests/test_market_160.js
node tests/test_analyst_152.mjs
```

If all checks pass:

```bash
git add docs/app.js docs/index.html docs/market.js docs/market.css export_json.py tests/test_market_160.js .github/workflows/film.yml UPGRADE_v1.6.0.md
git commit -m "FilmOS v1.6.0 - Competitive and Market Intelligence"
git push origin main
```

The installer expects v1.5.5, validates integration anchors, checks JS syntax, runs the new tests with your actual table-tools.js, and backs up changed existing files before applying. For another checkout use `bash install.sh /path/to/repo`. If still on v1.5.4 install v1.5.5 first. No automatic push. The existing push workflow will export/deploy data as configured; no new manual mode. If necessary use existing `export_analysis` to rebuild the public dashboard without crawler writes (requires existing permissions and secret). Do not run historical import just for this upgrade.

## Use

- Market Intelligence → release calendar by week for next 90 days, including dated catalogue titles and publicly verified planned projects in the export. Choose a prospective release date to see upcoming titles within ±7 days (including the next seven days beyond the calendar horizon). Existing catalogue date takes precedence over conflicting project dates; duplicate IDs or exact normalized titles/date are suppressed, not fuzzy matched. Calendar is not cinema-confirmed availability and does not estimate commercial risk.
- Choose release year (VN release date, not production year) and genre. Revenue benchmarks show latest valid VN cumulative observations up to today, rank, mean, median and sample size. Peer median excludes selected film; the cohort median includes all covered titles. Select a film to compare; source and observation date remain visible. Missing values are excluded, never replaced by zero. Reported zero is retained. Different observation dates mean the gross ranking is not a like-for-like final ranking.
- Equal-age comparison uses exactly day 3/7/30 (release date +2/+6/+29), verified cumulative BOV observations only. Conflicting same-day observations or multiple hosts for the same film/day are excluded; no interpolation, no extrapolation. Median includes selected film when available. Captured_at is only a tie-breaker, not the revenue date. These are not opening-weekend sales, which the existing schema/export does not independently verify. If no eligible data, show a dash and count 0.
- Distributor ranking: top 12 by sum of known film grosses, groups by recorded distributor label, including a combined label for co-distributors. Unknown distributor excluded; no imputed attribution, no share or profit. Genre: top 12 in selected full year, regardless of genre filter; genres overlap, so groups are not additive. Show covered/total and median to contextualize sample gaps.
- Recent view remains in Overview; technical coverage/monitor remains separate. All figures are from FilmOS, not a market census. No forecast, profit, ROI, or actual market share inferred from gross.

## Verification

39 new assertions with synthetic data cover date validation, VN/total scope, no future or pre-release revenue, missing vs zero, multiple snapshots, ranking, peer median, genre overlap, release calendar, duplicate/conflicting dates, horizon edge, exact age, unverified/conflicting observations, empty data and HTML escaping. Installer anchors checked against live GitHub v1.5.5 source, syntax/test installation exercised on a minimal integration fixture. Full repo checkout, live Sheet/export, browser deployment and production data not verified here. The installer validates the actual transformed JS on your machine; run the full original tests before committing.
