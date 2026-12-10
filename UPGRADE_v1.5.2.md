# FilmOS v1.5.2 – AI Data Analyst & Revenue Intelligence

Base: v1.5.1. Install patch ZIP with `bash install.sh` from extracted directory. Installer verifies target repository, SHA-256 and original version, backs up files to Downloads, and does not push or deploy.

## What changed
- Shared read-only revenue analyst used by Worker and dashboard. Joins film metadata/credits with total/VN observations by Film ID, and latest observation per normalized source domain. BOV old/new count as one domain. Distinct websites are not necessarily independent original sources.
- Export only `verified` revenue evidence with known film ID, valid public source URL, date, nonnegative VND integer and scope VN/period total. No raw `review` rows, reason/notes, or source credentials. This adds evidence for comparison, not to `BOX_OFFICE` or `BOX_OFFICE_LATEST`. Public publication must remain authorized; existing PUBLIC_DATA_ALLOWED gate is retained. Lifecycle projection exports only film_id/status, not manual notes or approval URLs.
- New read-only `export_analysis` workflow mode: regenerate JSON/dashboard without crawling or writing Google Sheets. It uses existing permissions and credentials. Scheduled crawling unchanged.
- Bounded analytical query view/measure/filter/sort/count schema; no SQL, code execution, arbitrary tables or writes. Existing local/DeepSeek queries remain. Unsupported or ambiguous wording falls back to existing safe response.
- Cache validated AI plans (per sender, database timestamp, question hash and relevant context, max 32, 120 minutes). No raw chat messages stored by this cache. Repeated cached plan still re-executes against DB. No second AI call; deterministic answer with source/date and limitations. Existing quotas unchanged.
- Dashboard tab Đối chiếu doanh thu: film/source search, year, minimum gap %, order by gap VND/%/number of sources, same-date label, links and film detail. No automatic correction to the primary revenue series.

## Data dictionary
| JSON field | Source | Use |
|---|---|---|
| films, film_credits | FILMS, FILM_CREDITS | title, release/production years, role filters |
| box_office | BOX_OFFICE | accepted dated revenue snapshots, never summed over time |
| box_office_latest | BOX_OFFICE_LATEST equivalent | existing representative total for standard ranking |
| revenue_evidence | REVENUE_EVIDENCE | verified public subset, comparison only |
| revenue_lifecycle_states | derived REVENUE_LIFECYCLE + films + BOX_OFFICE | per-film current classification |

Views: film_sources (gap_vnd/gap_pct/source_count), source_stats (film_count per domain), history_changes (change_vnd/change_pct), verified_unimported (revenue_vnd, exact observation not in main), lifecycle (title; final or not_final). Film filters can be combined with these views, subject to validation. Gap %=(max−min)/min; if min=0 and max>0, percentage is undefined. History changes compare last two captures of same URL with valid dates, not daily revenue; BOV without validated period marker excluded. Verified evidence means internal verification status, not proof that all figures are final or correct.

## Install and verify
```sh
cd ~/Desktop/film_project
python3 -m pip install -r requirements.txt && python3 -m unittest discover -s tests && node tests/test_analyst_152.mjs
```
Only after success, stage exact patch files:
```sh
git add worker/index.mjs worker/query.mjs docs/revenue-analyst.js docs/app.js docs/index.html export_json.py revenue_analyst_export.py .github/workflows/film.yml tests/test_analyst_152.mjs tests/test_analyst_export_152.py tests/test_ai_151.mjs tests/test_revenue_query.mjs UPGRADE_v1.5.2.md
git commit -m "FilmOS v1.5.2 - AI Data Analyst and Revenue Intelligence"
git push origin main
```
Wait for Actions success; if needed manually run `export_analysis` with default years. Confirm dashboard and JSON version 1.5.2. Then:
```sh
cd ~/Desktop/film_project/worker
npx wrangler deploy
curl -fsS -H 'Cache-Control: no-cache' "https://filmos-zalo.khaitringuyen.workers.dev/health?t=$(date +%s)"
```
Expect FilmOS webhook v1.5.2. No new secrets or Zalo webhook config.

## Bot tests
- Các film nào có nhiều nguồn doanh thu nhưng số liệu khác nhau?
- Phim nào có chênh lệch doanh thu giữa các nguồn trên 10%?
- So sánh doanh thu BOV và Cinematone của cùng một phim.
- Có bao nhiêu phim của Võ Thanh Hòa có doanh thu từ hai nguồn trở lên?
- Nguồn nào đang cung cấp nhiều dữ liệu doanh thu nhất cho FilmOS?
- Phim nào đang chiếu có doanh thu tăng mạnh nhất giữa hai lần crawl?
- Liệt kê phim có bằng chứng doanh thu nhưng chưa được đưa vào BOX_OFFICE.
- Những phim nào có doanh thu chưa được xác minh cuối kỳ?
- /conflicts [year], /sources [year], /changes [year], /evidence [year], /unfinalized [year], /more.

## Limitations
This is a bounded analytical engine, not an autonomous arbitrary SQL agent. Complex phrasings can still be rejected. No new sources crawled or revenues imported; no automatic finalization. No second AI generation call. Live GitHub Pages, Sheets, DeepSeek and Zalo deployment not tested here. No database schema changes. Existing backup/rollback: restore original files from installer backup and remove the newly introduced files if reverting (review diff first); then deploy matching old Worker and dashboard together.
