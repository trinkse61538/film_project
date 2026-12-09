# FilmOS v1.4.2 — Revenue Expansion & Interactive Dashboard

Requires crawler v1.4.0; compatible with v1.4.1 chatbot. Worker untouched.

## Install
```bash
cd ~/Downloads
unzip -o filmos_patch_v1.4.2.zip
cd filmos_patch_v1.4.2
bash install.sh
cd ~/Desktop/film_project
node tests/test_table_tools.js
git status
git add docs/app.js docs/index.html docs/style.css docs/table-tools.js multi_revenue.py export_json.py .github/workflows/film.yml tests/test_table_tools.js tests/test_multi_revenue_expansion.py UPGRADE_v1.4.2.md
git commit -m "FilmOS v1.4.2 - Revenue expansion and sortable dashboard"
git push origin main
```
Installer verifies base hashes and saves a backup in Downloads. It does not push or deploy. On Conflict do not force overwrite.

## Revenue
- Up to 3 Cinematone year lists per run, detail budget 25 (12 in scheduled live). Advance past empty/year-page errors; sample up to 5 unmatched titles as evidence. Shared URL state retained. Strict identity checks unchanged; no automatic creation of missing film metadata. Stop on source refusals, no bypass.
- DoanhThuPhim ranking parser now tolerates compact card boundaries. Undated values stay review-only. No new sources or API keys. Enable sources only with appropriate permission to collect and publish.
- Run revenue_discovery 2018–2023, then 2024–2026; repeat sequentially if useful. Check CINEMATONE_SCAN_142, CINEMATONE_142, DOANHTHUPHIM_142, MULTI_REVENUE_142 in CRAWL_LOG. Cursor uses exact range. Existing twice-daily schedule unchanged. Count unique films in BOX_OFFICE_LATEST, not snapshot rows.
- Resolve REVENUE_EVIDENCE review items against source and film identity, then approve only dated VN total revenue with sufficient evidence; use coverage/backfill and revenue_reconcile for missing metadata. No guaranteed increase in coverage.

## Dashboard
Primary list tables: click headers to toggle ascending/descending. Numeric, Vietnamese text and date sorting, blanks last. Sort before pagination (50 rows/page) and CSV export. Compact billion/million or full VND, raw values retained in CSV, timestamps displayed in VN time, date-only values not shifted. Film links open profiles in film/box-office tables. Quality summary tables unchanged. No schema, Worker, secret or hosting changes.

## Testing
84 Python tests; 14 new JS table assertions and existing JS suites passed. Chromium DOM smoke test with 60 synthetic films: sorting, currency, VN time, pagination, CSV, filtering and profile. No live source fetch or deployment tested in this patch.
