# FilmOS v1.3.4 – Revenue Discovery & Smart Query

Requires v1.3.3 (or the identical files). No changes to sheet headers, service account, GitHub Pages domain, Zalo webhook URL or Durable Object migration. Existing observations are preserved. No paid data service, no DeepSeek during crawling. Only use BOV/TMDB and publish their data if permitted. Robots rules, request limits and blocking remain enforced.

## Installation (macOS)

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.3.4.zip
cd filmos_patch_v1.3.4
bash install.sh
cd ~/Desktop/film_project
git status
python3 -m unittest discover -s tests
node tests/test_revenue_query.mjs
git add revenue.py worker/query.mjs worker/index.mjs worker/wrangler.toml .github/workflows/film.yml tests/test_revenue_discovery.py tests/test_revenue_query.mjs UPGRADE_v1.3.4.md
git commit -m 'FilmOS v1.3.4 - Revenue Discovery and Smart Query'
git push origin main
cd worker
npx wrangler deploy
curl -fsS "https://filmos-zalo.khaitringuyen.workers.dev/health?t=$(date +%s)"
```

Python tests require installed requirements (`python3 -m pip install -r requirements.txt` in your existing virtual environment). The installer refuses unexpected local file contents. It does not push, deploy, or edit secrets. Backups live in Downloads; compare any conflict before replacing. Worker secrets remain in Cloudflare. Expected health: `FilmOS webhook v1.3.4`.

## Backfill

Wait for push-triggered sync to finish, then manually run `boxoffice_backfill`, start 2019, end 2026. Use one workflow at a time. Look at `CRAWL_LOG` / source `BOV_REVENUE_134`, `BOX_OFFICE_LATEST`, `BOX_OFFICE_QUEUE`. The scheduled sync remains 07:00/19:00 Vietnam time, without a year filter. It is not guaranteed to start at the exact minute.

- A legacy `review` row with `unmatched_or_no_public_total` can be considered once ahead of the old next_due, within existing request limits; new outcomes set differentiated reasons and due dates. No blanket reset of blocked/retry rows.
- Prefer candidate title slugs and Vietnamese archive heading links; homepage links are only used for catalogue/mapped candidates. Probe up to 20 new title slugs per backfill (8 for sync); these are hypotheses, not verified identities. Existing 70/48 detail-page limits and 3-second minimum interval remain. Explicitly foreign unmatched pages are marked foreign; unknowns remain review. Archive pages repeated within a run are detected. A few publicly indexed detail URL seeds assist discovery.
- Match normalized exact title with independent date/director evidence; unique longer exact titles plus year may match if actually found in Vietnamese archive during that run. Subtitle variants require matching VN date AND director. Conflicts or ambiguity remain review. No guessed amount or global revenue. Up to five reverse TMDB searches per run for unmatched archive pages with a public total and year, only with TMDB permission/token. New films require exact title, VN production country and date/director evidence. Only new confirmed TMDB films are inserted. No automatic press revenue scraping; approved SOURCE_IMPORT remains available.
- Log fields: slug_candidates, reverse_added, foreign, unmatched, no_total, repeated_pages, snapshots, coverage. `snapshots` counts observations, not necessarily new unique films. `BOX_OFFICE_LATEST` is the distinct coverage measure. An HTTP 404 slug hypothesis waits 30 days; unresolved identities wait two days; missing public total waits seven days. No guarantee all films have public BOV totals or correct slugs.

## Zalo

After deploying Worker, send `/reset`, then `kiểm tra xem database có bao nhiêu film có chính xác doanh thu rồi`, then `cho tôi thông tin tựa của các film trên`, then `/more`. New commands: `/revenue`, `/revenue 2025`, `/revenue count`, `/revenue count 2019-2026`, `/missing 2025`, `/top 20`, `/status`, `/ai`. Counts deduplicate film IDs and use latest sourced VN total only. They are observed values, not audited exact revenue. The full list is paginated. Context TTL is two hours. AI limits: 100/chat/day, 300/system/day (attempts, including failures); `/ai` shows chat usage and global cap, not remaining global quota. These limits can be changed in wrangler.toml; keep a cost ceiling. Simple revenue queries bypass AI entirely. Unknown complex requests still use existing DeepSeek flow. No API keys in repository. Existing web search unchanged. Test mock webhook, not live Zalo/DeepSeek.
