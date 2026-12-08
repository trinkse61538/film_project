# FilmOS v1.3.3 – Stable Crawler & Year Filter

Base: v1.3.2, repository trinkse61538/film_project. No database migrations, no new credentials, no changes to Cloudflare Worker or existing 07:00 / 19:00 (UTC+7) schedule.

## Installation
Download ZIP to Downloads, unzip, `cd ~/Downloads/filmos_patch_v1.3.3 && bash install.sh`. Installer validates remote and exact checksums before any file write; existing changed files are backed up to Downloads. It does not push or deploy.

In `~/Desktop/film_project`, run `python3 -m unittest discover -s tests`, then the three existing Node tests if dependencies installed. In a clean checkout with dependencies installed, commit only:

```
git add .github/workflows/film.yml crawl.py enrich.py revenue.py export_json.py docs/app.js tests/test_stable_crawler.py UPGRADE_v1.3.3.md
git commit -m "FilmOS v1.3.3 - Stable Crawler and Year Filter"
git push origin main
```

Push triggers a normal `sync`; after it completes, run `boxoffice_backfill` manually on main with `start_year=2019`, `end_year=2026`. Other examples: `2024–2026`, `2019–2023`, `1900–2018`. Values are inclusive and must be ordered 1800–2100. `backfill` still uses its existing TMDB year range. Other modes ignore the range. Default end year remains 2026 in the form; change manually for future years.

The BOV archive is not a year-specific API: up to four pages and 70 film details are inspected per manual historical run (100 HTTP requests overall, excluding robots fetch). Known verified mappings outside the range are skipped; newly discovered pages may need inspection before their year is known. The selected year uses the matched VN release date if available, otherwise the catalogue release year. Unknown years go to review. No deletion, no date inference from revenue observation timestamps. All ranges share existing archive cursor and queue; changing ranges does not restart or erase them. Existing cooldowns and snapshot dedup remain in force. A successful run can add zero rows if no eligible records found, no permissions, or all eligible snapshots already exist. Scheduled `sync` is unfiltered and prioritizes active films under existing HOT/WARM/COLD policy. GitHub cron can run late; no guarantee all eligible films are observed twice per day.

## Stability
Wikidata: 15 IDs per batch, max two attempts, 8s connect/25s read timeout; stop after two consecutive failed batches or explicit 401/403/429/451. Successful batches are persisted immediately. Log `partial` / `failed` explicitly; source fetch failures do not block enrich export. RSS request errors are also nonfatal in enrich; actual Sheet errors (e.g. gspread APIError), unexpected exceptions and TMDB failures remain failures for manual enrich. No false success for an optional source. Existing sync workflow may continue past failed stages and still publish last valid data; inspect CRAWL_LOG.

`WIKIDATA_ALLOWED` may be enabled if authorized, or kept false. BOV, TMDB and other access/publication flags must reflect actual permission; no paid service added. No bypass of robots, paywalls, access restrictions or masked numbers. Revenue source label now `BOV_REVENUE_133`; old snapshot ID prefix and mappings preserved.

## Verification
- `CRAWL_LOG`: look for `BOV_REVENUE_133`, `range=2019-2026`, `coverage=N/M`, `VN_date_coverage=N/M`, `outside`, `unknown_year`, `snapshots`, `errors`. Check `WIKIDATA` status separately even if workflow green.
- `BOX_OFFICE_LATEST`: unique films with revenue; `BOX_OFFICE`: observations. The total may include previously collected films outside the chosen range.
- `https://film.khaitringuyen.com`: version v1.3.3 after successful export and deploy. Quality tab shows coverage per release year (all DB films and films with VN release dates separately) and source freshness. Box Office and History year filters now refer to film release year, not observation year. Source freshness warning after 48h is a heuristic, not a data quality certification.
- Cloudflare `/health` unchanged; no redeploy required. Bot consumes updated public JSON after sync.

## Limits
Tests use mocked network and data; no live BOV/Wikidata/Sheets writes performed during patch development. Range cannot guarantee every title or historical date; unknown and unmatched films still require source checks. Archive pagination and source HTML may change. Existing Google Sheets quota throttle preserved. No additional paid feed or new news-revenue crawler. Coverage is relative to stored films, not market-wide. Revenue snapshots are observation dates, not historical daily sales. No guarantee of automatic exact-time execution.
