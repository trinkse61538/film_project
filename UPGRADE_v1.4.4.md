# FilmOS v1.4.4 — Grouped Revenue & Recent Coverage

## Install (requires v1.4.3)
Unzip in Downloads, run `bash install.sh`. The installer checks origin and SHA-256 for all files before writing, backs up modified files to Downloads, and does not push/deploy. If conflict, stop and inspect local edits. Existing Sheet rows, IDs, credentials, Worker and all scheduled times are unchanged.

From `~/Desktop/film_project`:
```
git status
python3 -m unittest discover -s tests
node tests/test_history_groups.js
git add docs/app.js docs/index.html docs/style.css docs/table-tools.js export_json.py revenue.py multi_revenue.py .github/workflows/film.yml tests/test_history_groups.js tests/test_recent_revenue.py UPGRADE_v1.4.4.md
git commit -m "FilmOS v1.4.4 - Grouped history and recent revenue"
git push origin main
```
Use the existing virtualenv if needed for Python dependencies. No Cloudflare deploy required.

## Dashboard
Lịch sử doanh thu defaults to one row per film ID; expand the mốc button for all observations. Title opens existing film profile. Switch to Toàn bộ mốc for flat CSV/history. Sort before pagination; change_vnd and change_pct compare the two latest distinct observations from the exact same source URL only. Missing comparable observations or zero denominator => em dash. A change is a change in reported cumulative gross, not sales within a time period. Data Monitor flags normalized title/original title and release-year collisions; no automatic merging. Existing profile chart retained. No new sheet or schema migration.

## Recent revenue
- BOV: four verified candidate page slugs added, recent missing known film titles prioritized within existing crawl quotas. No bypass, no retry before due except existing legacy rules. Crawled gross still validated before import.
- Cinematone: four source URLs (Mưa Đỏ, Mang Mẹ Đi Bỏ, Truy Tìm Long Diên Hương, Bóng Ma Nhà Hát) prioritized in their year. Exact normalized title plus identical VN release date may resolve a one-year catalogue mismatch; other date conflicts remain review. Reevaluate old review evidence each run. Auto live discovery defaults to current year and previous two years; manual historical ranges remain available.
- Optional opt-in `DANTRI_REVENUE_ALLOWED=true` and `TIENPHONG_REVENUE_ALLOWED=true`, only after permission to crawl, store and publish. Dân trí year-end 2025 report (31/12/2025) and Tiền Phong 2026 report candidate (09/12/2026) parsers are restricted to the specific reviewed articles, title patterns and domestic market context; date must be present. Reported rounded gross uses publication date, not a claimed exact transaction cutoff. Tiền Phong full HTML not verified live; parser may produce zero. If source denies requests or robots unavailable, stop that source. No paid API, no DeepSeek use. Existing revenue not overwritten by supplementary reports. New report sources remain off by default.
- Source URLs are in `multi_revenue.py` and `revenue.py`; evidence goes to existing REVENUE_EVIDENCE, matching verified candidates to BOX_OFFICE. Existing manual approvals/rejections are preserved. No global revenue substitutions.

## Run order
After push sync finishes: `revenue_discovery` 2024–2026, then `revenue_reconcile` 2024–2026, then `boxoffice_backfill` 2024–2026. Repeat only if logs show productive progress; manual 2018–2023 when needed. `film_discovery` schedule stays 07,11,15,19,23h VN; full sync/revenue 07 and 19h VN. Monitor CRAWL_LOG `MULTI_REVENUE_144`, `CINEMATONE_144`, `BOV_REVENUE_144`, `DANTRI_144`, `TIENPHONG_144`; `latest` unique films not snapshots. No guaranteed increase until live checks.

## Tests
107 Python tests, all existing JS suites plus 14 history assertions; Chromium DOM interaction checked with 57 fake film records/58 observations, no network access. Live source/Google Sheet writes not tested. No automatic permissions or source settings changed. The 2026 report adapter is experimental. No automatic CGV/Beta playing status: schedule dates alone cannot determine if a film is still screening.
