# FilmOS v1.5.4 — Historical Revenue Mining

Base: v1.5.3 (228 films with VN revenue as reported on 10 Dec 2026). Target: 300. This patch adds 50 cited historical research candidates (2010–2023), not 50 guaranteed new films. Existing catalogue and accepted gross are matched at run time; no IDs guessed, no automatic approval, no scraping or new APIs. Sources include year-end reviews, Tet retrospectives, distributor/producer reports, and low-gross titles. Some data are approximate or cumulative milestones; publication date is a proxy where exact observation date is unavailable. Verify gross vs producer share, Vietnam-only scope, observation date, rights and exact film before approval. Older titles may be absent from the catalogue or have differing production and release years: review manually; never auto-create or fuzzy-match them.

## Install

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.5.4.zip
cd filmos_patch_v1.5.4
bash install.sh
cd ~/Desktop/film_project
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests
node --check docs/app.js
node tests/test_analyst_152.mjs
```

The installer expects v1.5.3 and exact integration anchors. For a different folder: `bash install.sh /path/to/film_project`. It creates a backup beside the repo. No push, sheet modification or secret access by installer. Only after tests succeed:

```sh
git add historical_mining.py historical_press_154.tsv tests/test_historical_mining_154.py UPGRADE_v1.5.4.md export_json.py docs/index.html docs/app.js .github/workflows/film.yml
git commit -m "FilmOS v1.5.4 - Historical revenue mining"
git push origin main
```

## GitHub Actions

Use FilmOS - Crawl and Dashboard, Run workflow, `historical_mining_preview`, start_year `2010`, end_year `2026`. Preview reads Sheets and outputs audit and queue, does not write Sheets; normal workflow still exports/deploys permitted dashboard data. After inspecting Summary, run `historical_mining` with same range. The new modes do not run on a schedule. Original schedule, source opt-in, Worker and chatbot remain unchanged.

In SOURCE_IMPORT filter `import_id` beginning `press154:`. Review each source, including notes retained in TSV, and change only valid candidates to `approved`. For questionable or ambiguous values leave pending or reject. Do not approve all blindly. Run `import`, then `revenue_completion` (2010–2026). Dashboard recalculates coverage from existing latest valid revenue logic. The target panel shows actual count, progress and missing count; no pending rows are counted. New seed runs skip existing accepted, pending/approved and previously reviewed same-source/date rows.

## Summary

`HISTORICAL_MINING_154`: staged, covered, already_waiting, previous_decision, not_in_catalogue, ambiguous, date_mismatch, not_vn, outside_range, invalid, latest and remaining. Absent/ambiguous films are not inserted. Up to 120 missing films with known VN release date and three manual research links (press, annual recap, low gross), prioritized by theatrical metadata and historical period. Search links are not revenue. The 300 target cannot be guaranteed. Existing source data quality rules remain unchanged.

## Verification

New standalone Python tests cover all seed rows, identity, scope/date/source, invalid amounts, deduplication, preview, and mocked write boundary. Full original repository test suite and real GitHub Actions/Sheets writes require running on your checkout. No access to deployed live catalogue during patch preparation; seed count is not a count of new eligible films. No automatic production deployment performed here.
