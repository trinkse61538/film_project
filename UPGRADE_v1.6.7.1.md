# FilmOS v1.6.7.1 — Upcoming Discovery Hotfix

Requires FilmOS v1.6.7. No new secrets, no scheduler deployment, no Telegram changes, no schema migration. Existing source permission flags still apply. Install from a clean local checkout of main. Installer checks exact source anchors, compiles changed Python files, tests new helpers, and backs up overwritten files outside the checkout before writing. It does not push or access production Sheets.

## Install

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.7.1.zip
cd filmos_patch_v1.6.7.1
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && git diff --check
```

Only commit if tests pass:

```bash
git add upcoming_intelligence.py film_discovery.py release_watch.py export_json.py docs/index.html .github/workflows/film.yml tests/test_upcoming_1671.py UPGRADE_v1.6.7.1.md
git commit -m "FilmOS v1.6.7.1 - Upcoming discovery hotfix"
git push origin main
```

## First run

Actions → FilmOS - Crawl and Dashboard → Run workflow → main → `upcoming_discovery` → leave schedule_slot empty. The mode uses rolling dates (start_year/end_year inputs ignored). It refreshes TMDB near and longer windows, crawls enabled calendar sources with existing network limits, stages new projects, then publishes dashboard. An ordinary code push uses read-only projection during export and can show existing eligible films even before discovery runs. It does not write Sheets on push.

Check Build log: `RELEASE_WATCH_161`, `MOVEEK_143`, `FILM_DISCOVERY_143`, `UPCOMING1671 visible=...; dated=...; undated=...; writes=...`. Compare before/after project count and inspect dates/sources, not merely workflow green. `release_watch` automatically uses the new logic at existing scheduled slots. Manual `film_discovery` also syncs project catalog. No extra cron jobs.

## Rules

* 730-day prospective horizon (30-day near-term priority retained); TMDB list paging bounded (2 pages/window, 24 details per refresh), existing cooldown and permission checks retained. Additional primary-date year discovery can find planned titles with future world date but no confirmed VN date; that date is not copied to VN field. Existing planned films without VN date can appear without a date. Films truly absent from API/lists, or only announced in press, still need verified evidence; new press extraction is not included.
* Moveek annual list recognizes date-prefixed anchors; detail parser checks title and one unambiguous date. Mixed-country calendar requires explicit Vietnam country on detail; annual Vietnamese list is treated as a country claim unless contradicted on detail. Existing TMDB/two-source rules for creating a canonical FILMS record remain. Single-source verified annual/detail candidates may be listed as `Lịch dự kiến · Moveek (1 nguồn)` in UPCOMING_PROJECTS, not canonical FILMS. `public_verified` here means the source claim was checked, not the date is guaranteed. No fabricated release dates, credits, or revenue.
* Existing verified project rows take precedence; auto entries use stable IDs and avoid duplicates by identity/title alias. Existing manual decisions are preserved. Auto film project rows no longer eligible are marked archived; existing manual rows are not deleted. Export filters past dates and explicitly canceled/released films. No private project fields exported. Conflicting fresh dates/title on existing auto Moveek project move that row to review and create a REVIEW_QUEUE record; it will not be automatically overwritten. Other identity conflicts remain in FILM_DISCOVERY. To resolve, verify the source and update the appropriate Sheets record explicitly; do not blindly approve.
* `FILMS` and `UPCOMING_PROJECTS` are still separate tables. Export builds a deduplicated projection with eligible FILMS plus approved project records, including source-only candidates. New project count is not promised. Data coverage depends on source access, source availability, permission and budgets. Do not bypass robots/HTTP restrictions.

## Validation and limitations

24 new unit tests using synthetic HTML/data, no real API or Sheets writes. Exact installer anchors checked against main commit 735efd2ed96cc348de43e86dcd6453669f1107a8. Public Moveek rendered pages checked for date-prefix links and detail date labels. Raw production crawler HTML not available in this environment; full repo checkout blocked by DNS/network, so run full tests locally and verify actual logs after deploy. No production modification made by this patch creation.

## Rollback

Revert the hotfix commit and push. Existing auto records in UPCOMING_PROJECTS have prefix `up1671:`; old exporter may display them if public_verified, so archive those records explicitly if reverting their visibility is required. Do not delete manual projects or FILMS records. The installer backup contains pre-hotfix source files only, not the Sheets database.
