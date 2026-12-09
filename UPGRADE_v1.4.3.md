# FilmOS v1.4.3 — Film Discovery Engine

Requires v1.4.2 source. No changes to credentials, revenue calculation, Worker or existing sheet headers. The installer checks old file checksums and creates a backup. It does not push or deploy.

## Install

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.4.3.zip
cd filmos_patch_v1.4.3
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests
node tests/test_revenue_query.mjs
git status
git add film_discovery.py film_identity.py crawl.py coverage.py enrich.py schema.py export_json.py docs/app.js docs/index.html .github/workflows/film.yml tests/test_film_discovery.py UPGRADE_v1.4.3.md
git commit -m "FilmOS v1.4.3 - Multi-source film discovery"
git push origin main
```
Use existing venv / requirements if local Python dependencies are unavailable. GitHub runs tests itself. Do not add secrets.

## Permission flags

Repository Variables: `MOVEEK_ALLOWED` and `GALAXY_DISCOVERY_ALLOWED` default off. Set true only if permission for automated retrieval and publication has been established. `CINEMATONE_ALLOWED`, `TMDB_ALLOWED`, `PUBLIC_DATA_ALLOWED` keep existing values and permission requirements. No new paid API. A 403/429 or unavailable/disallowed robots.txt stops that source; no access bypass. Moveek and Cinematone scan public annual lists and detail pages; Galaxy adapter is a targeted corroboration of the public Bóng Ma Nhà Hát URL only, not a full cinema crawler.

## Schedule

Full sync at 07:00/19:00 VN. Discovery only at 11:00/15:00/23:00 VN. Scheduled discovery scans previous/current/next VN release year; per source at most 12 detail pages and 24 HTTP requests (including robots), at most 10 targeted TMDB searches per run. GitHub may delay jobs. Runs serialized by existing concurrency group.

Manual `film_discovery` mode: set start_year=2026, end_year=2027 (one to three years only). 2011+ for Moveek, 2018+ for Cinematone. For historical coverage run e.g. 2024–2026, 2021–2023. Current annual pages can be incomplete; pagination/AJAX load-more is not implemented in this version. Source failures yield partial logs; the export still occurs if sheet writes succeed.

## Identity and verification

Source observations in new tab `FILM_DISCOVERY` (24 tabs total); pending or review entries are not published as films. A unique existing VN film with matching normalized title and exact VN release date can be linked. Targeted TMDB search requires unique title, production country VN and same VN date. Two distinct enabled sources agreeing on title/date can create a stable `filmos:` ID if no conflicting existing title or competing source dates. Later TMDB match preserves this ID and updates tmdb_id and credits; unclear matches are skipped, never automatically merged. Differing titles across languages may still require manual review. No fabricated release date, status, revenue or production year. Source claims are not independent audited proof. Historical dates are labeled listed, future dates announced. Genre/cast fields may remain empty. No revenue inferred from the new sources; the existing revenue pipeline can subsequently match films using title/date.

## Validate

Actions → film_discovery → 2026–2027. Check actual Sync Google Sheets logs, not mock test logs: `MOVEEK_143`, `CINEMATONE_143`, `GALAXY_143`, `FILM_DISCOVERY_143`. New metrics `new_local`, `new_tmdb`, `linked_observations`, `errors`. Data Monitor shows source observations, new linked films, local IDs and upcoming dates. `FILM_DISCOVERY` may contain candidates not visible on dashboard. Search `/film Bóng Ma Nhà Hát` after successful JSON export and Pages deploy. If sources blocked or no verified match, inspect `reason`, do not force publication. Galaxy corroboration only runs when enabled. No Cloudflare deploy needed: Worker accepts generic film IDs. Existing web sorting and number formatting remain intact.

## Tests and limits

100 Python tests (16 discovery-specific) with mocked source pages including Bóng Ma Nhà Hát; existing JS suites checked. Parser fixtures based on public rendered page structure, not verified against live raw HTML or GitHub runner. No live Google Sheets writes, API calls or deployment performed. Public source page URLs: https://moveek.com/phim-viet-nam-2026/ ; https://moveek.com/phim/bong-ma-nha-hat/ ; https://www.galaxycine.vn/dat-ve/bong-ma-nha-hat/ ; https://cinematone.info/movies/nations/vietnam/2026.htm . Robots and permission not verified here.
