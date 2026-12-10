# FilmOS v1.6.1 — Live Box Office & Release Watch

Base v1.6.0 (verified source anchors on main, 10 Dec 2026). This patch prioritizes Vietnamese theatrical films, not all imported foreign titles. No changes to Sheets schema, Worker or chatbot. No historical seed batch. No direct deployment by installer.

## Installation

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.1.zip
cd filmos_patch_v1.6.1
bash install.sh
cd ~/Desktop/film_project
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests
node --check docs/app.js
node tests/test_executive_155.js
node tests/test_market_160.js
node tests/test_analyst_152.mjs
```

For another checkout: `bash install.sh /path/to/film_project`. Installer validates exact anchors, syntax and backup before writes. If any test fails do not push. Only after all tests pass:

```bash
git add live_priority.py release_watch.py bov_live.py film_discovery.py docs/executive.js docs/app.js docs/index.html export_json.py .github/workflows/film.yml tests/test_live_priority_161.py UPGRADE_v1.6.1.md
git commit -m "FilmOS v1.6.1 - Live box office and release watch"
git push origin main
```

## GitHub Actions

After push workflow completes, manually run `release_watch`, then `revenue_live`. No year fields needed for these modes; the range is calculated in Vietnam time and spans New Year. `revenue_hot` is the recent-only subset. Existing source opt-ins remain necessary (TMDB_ALLOWED, TMDB_TOKEN secret, MOVEEK_ALLOWED, CINEMATONE_ALLOWED, GALAXY_DISCOVERY_ALLOWED, BOV_ALLOWED / BOV_NEW_ALLOWED and PUBLIC_DATA_ALLOWED, only if authorized). No new paid API required.

Scheduled attempt times (Vietnam):
- 07:17 / 19:17: existing live BOV runs, priority missing revenue for films released 0–30 days ago, then fresh listed films (up to 90 days old), then other eligible films. Preserve 12h source/URL failure cooldown and 48-job limit.
- 01:17 / 13:17: `revenue_hot` only (recent 0–30 days and fresh list evidence up to 90 days). Six-hour observation slots, not a promise of 6-hour successful refresh. Keep older existing live cadence and final-review protections. Existing legacy fallback restriction when a trusted newer BOV source has previously succeeded is preserved.
- 11:17 / 15:17 / 23:17: `release_watch`. TMDB regional release-date discovery -30/+30 days, 2 pages per window, max 24 movie details per run, 24h per-ID refresh, 12h source error backoff. Existing Movie discovery (Moveek annual VN list, Cinematone, Galaxy) uses listing hints and date windows to prioritize; per-source maximum remains 12 detail checks, with existing opt-in and robots policy. The original morning sync/annual discovery and historical jobs are retained.
- Moveek public listing URLs: https://moveek.com/dang-chieu/ and https://moveek.com/sap-chieu/. List links are hints, not film identity or verified showtimes. Upcoming card dates are hints, full detail date/country must pass the existing VN verification. Existing known film title/date matching can record `listed_now` for up to 24h, used for revenue priority. No broad foreign-film ingestion or new showtime scraping. Unknown dates or reschedule conflicts are not auto-overwritten; check REVIEW_QUEUE or FILM_DISCOVERY. Existing annual discovery has bounded coverage and may miss titles.

## Mẹ Mìn regression

Source title `Mẹ Mìn: Giao Kèo Với Quỷ`, source BOV old date 27/11/2026, confirmed actual VN date 02/12/2026, Jack Carry On. The narrowly scoped rule requires exact full title + unique VN catalogue identity + the known date pair + exact BOV URL; no blanket tolerance for other titles. New BOV explicit total may auto-import with verified title/year/director/scope; old BOV explicit total may auto-import with the curated identity. No release date is changed. Source evidence:
- https://v1.boxofficevietnam.com/movie/me-min-giao-keo-voi-quy/
- https://moveek.com/phim/me-min/
- https://www.galaxycine.vn/dat-ve/me-min/
- https://v1.boxofficevietnam.com/pricing-plan/ (free per-film total, distinct from daily/weekend rankings)

On the legacy page the label is only `Doanh số`. Default: if identity/amount pass and film has no accepted revenue, stage a candidate `live161:` in SOURCE_IMPORT for manual review. If crawler cannot get that candidate, stage sourced fallback 26.37 billion VND from Tiền Phong published 08/12/2026 (publication date proxy; underlying observation may be earlier): https://tienphong.vn/nguy-co-lo-nang-voi-du-an-cua-thuy-ngan-steven-nguyen-post1901116.tpo . This is pending, not a final gross or a fake current value. Do not approve a row without checking source scope, period, rights, and as-of date. Run `import`, then `revenue_live` to refresh.

Optional GitHub repository variable `BOV_LEGACY_DETAIL_TOTAL_ALLOWED=true` only after confirming permission and that the default unfiltered legacy detail amount represents the VN cumulative gross per source terms. This enables recurring automatic use of the narrow Mẹ Mìn generic-label case (not other films). Snapshot prefix `bov161v1:` is labeled source convention, not explicit cumulative/final, excluded from exact Day 3/7/30 benchmarking and final-lock verification. If ambiguous labels, multiple amounts, date filters, conflicting identity or access errors, do not auto-import. No paywall bypass; no forced retries. Missing revenue remains unknown, not zero. Optional flag does not guarantee live access or source availability.

## Dashboard

Tổng quan: 30-day upcoming list/count, recent revenue source observation date, `Chờ số liệu` if absent, `Mốc cũ` if observation >2 days old. The 30/60/90-day recent film filter remains. Release-date proximity is not proof of current showtimes; no fake daily/weekend series. Market Intelligence and data management tabs are retained. Existing data not modified by installer.

## Verification and limitations

17 targeted logic tests executed locally against mock/extracted dependencies, including identity/date pair, labels, listing expiry, cross-year date range and dedupe. Executive JS transformed from previous payload syntax-check and two horizon assertions passed. Exact integration anchors checked against GitHub v1.6.0. Full original suite, transformed backend in the actual checkout, live access from Actions, Google Sheets and deployment not verified in this environment. Use the provided full test command before push. Production result for Mẹ Mìn and counts depend on source access and review. No automated discovery of every current showtime or every film; full multi-source live revenue adapters and daily/weekend totals are not added in this patch.
