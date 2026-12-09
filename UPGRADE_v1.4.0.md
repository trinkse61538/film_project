# FilmOS v1.4.0 — Multi-source Revenue (pilot)

Base: v1.3.5. No Worker changes, no paid API, no new credentials, no deletion of old rows.

## Install on macOS
Download ZIP to ~/Downloads, unzip and run `bash install.sh` inside extracted folder. The installer requires the existing repo ~/Desktop/film_project with its expected origin, checks SHA256 before changing files, backs up overwritten files in Downloads and never pushes/deploys automatically.

```
cd ~/Desktop/film_project
git status
git add .github/workflows/film.yml schema.py export_json.py multi_revenue.py tests/test_multi_revenue.py UPGRADE_v1.4.0.md
git commit -m "FilmOS v1.4.0 - Multi-source revenue"
git push origin main
```

## Permissions and GitHub variables
The new variables default to disabled. Enable individually only after confirming the source permits automated retrieval, storage and intended redistribution. Viewing free pages does not imply permission. `PUBLIC_DATA_ALLOWED` still controls export. No source is bypassed; missing or disallowing robots.txt, 401/403/429/451 stop that source. Redirects stay on explicitly allowed HTTPS hosts; every target is checked. No paid data, login, hidden elements or search-engine scraping.

- CINEMATONE_ALLOWED: public year catalogue and film profit pages (2018 onwards). Source table must explicitly label Vietnam, date and FX. USD values are rounded and converted with source FX; do not treat these as exact VND figures.
- DOANHTHUPHIM_ALLOWED: visible all-time ranking parser (experimental). Missing observation dates mean **review only**, never auto-published. Reviewer must confirm title, territorial scope, dated original figure and source; set `film_id`, `as_of` ISO, `status=approved` (do not approve approximate/lower-bound values as exact totals). For a different original source use existing SOURCE_IMPORT. This adapter does not yet crawl individual milestone articles.
- PRESS_REVENUE_ALLOWED: narrowly scoped VietnamNet 2024 retrospective, ten dated amounts (as of 2024-12-20). The publication states written permission is required to republish its information; keep disabled until permitted. Other news/publisher sources remain manual SOURCE_IMPORT; generic news extraction is not included.

## First run
After push, in Actions choose `revenue_discovery`, start_year=2024, end_year=2024. Repeat if needed, then 2019–2026. `revenue_live` runs BOV plus a bounded secondary discovery batch; `revenue_reconcile` rechecks existing secondary candidates, not the old BOV queue. Existing boxoffice_backfill remains unchanged. Sync runs at 07:00 and 19:00 VN, subject to GitHub delay. Do not run workflows concurrently. Cinematone processes up to 25 detail URLs per discovery and 12 per live batch; one year at a time, with cursor and 7-day per-URL cooldown. It only probes titles already matched uniquely in the Vietnamese catalogue; no TMDB additions in this adapter. Missing films may require existing coverage workflow or manual mapping. DTP and press each fetch one index/article per eligible run.

## Storage
Two additive private Sheet tabs: REVENUE_EVIDENCE (candidate, source, date, original currency/amount, FX, matching status and reason), REVENUE_DISCOVERY_STATE (cursor and cooldown). New evidence is not exported directly. Only dated eligible observations are added to BOX_OFFICE when the film lacks an existing valid VN total; no overwrites or sums across sources. Same-date conflicting candidate figures are withheld. No automatic secondary-source refresh for films already covered; BOV continues updating its existing tracked titles. All published sources share the existing JSON schema and Worker keeps functioning. `BOX_OFFICE_LATEST` holds distinct film IDs, not snapshots. Ranking uses the existing latest-observation rule; source precision and time differ, so compare with care. Do not enter false dates to approve candidates.

`CRAWL_LOG`: CINEMATONE_140, DOANHTHUPHIM_140, PRESS_140, MULTI_REVENUE_140. `new_films` counts new unique films; `latest` counts all films with revenue. The old BOV log remains BOV_REVENUE_135. Source-specific errors do not stop other sources; spreadsheet/storage failures still fail the workflow. No raw source HTML, credentials or private candidate rows are published.

## Validation and limitations
The parsers have fixture tests based on the public page structures viewed during research, not live crawler validation on GitHub. Cinematone actual HTML may differ, and permission/robots/network restrictions may block retrieval. DoanhThuPhim is experimental; no automatic ingestion of its undated list. Box Office Mojo not integrated (annual/territory/currency semantics need further validation), generic publisher and RSS revenue extraction not included. There is no guaranteed number of new films. New sources are deliberately opt-in. If nothing is added, inspect the source logs and evidence statuses rather than repeatedly running. Source totals may be rounded estimates and not audited accounts.

Sources examined:
- https://cinematone.info/movies/nations/vietnam/2024.htm
- https://cinematone.info/movies/profit/Mai-Movie-2024.htm
- https://cinematone.info/movies/profit/Lat-Mat-7-Mot-Dieu-Uoc-2024.htm
- https://doanhthuphim.vn/tong-hop
- https://vietnamnet.vn/10-phim-viet-lo-nang-nhat-2024-canh-nong-khong-cuu-noi-doanh-thu-cham-day-2355405.html
