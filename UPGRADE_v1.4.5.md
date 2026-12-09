# FilmOS v1.4.5 — Revenue Recovery Engine

Patch for v1.4.4. No credentials, no schema migration, no deletion of historic snapshots, no Worker changes. No new paid data APIs.

## What changed
- `revenue_recovery.py`: reuse dated stored evidence, exact normalized titles and a small explicit year-specific alias table; independent director evidence required for discrepant or missing VN release dates. No automatic merge of unrelated IDs or overwrite of date fields. Targeted TMDB reverse lookup (20 titles manual, 8 automatic); two independent permitted metadata observations needed to create a local ID. Includes Bóng Ma Nhà Hát public detail seed URLs, not hardcoded revenue.
- DoanhThuPhim: parse ranked cards and links; only dated, explicitly domestic cumulative report on the detail page can be promoted, and unique title/year/director match must hold (or exact date). Rounding qualifiers such as “hơn” and “gần” remain review. The ranking itself remains undated evidence. Detail parsing is experimental; public index content was inspected, raw runner HTML not verified live.
- Reopen at most 30 BOV identity failures per run, only with a unique missing-film slug match, once per URL per 7 days. No retry reset for blocked, 404, foreign or disabled entries. Reopened URLs are processed by normal `boxoffice_backfill` with its existing safeguards.
- Moveek fallback for public annual calendar layout with date-adjacent links. Existing strict heading/URL checks remain. No paywall or robots bypass.
- Optional `MOJO_ALLOWED` (default off): read at most two annual Vietnam Box Office Mojo pages each run; store original USD annual gross only in REVENUE_EVIDENCE as `calendar_year`, `review`. Never publish as total VND, never infer FX. Experimental.
- Revenue Gap monitor in Chất lượng and Data Monitor: passed VN release date + TMDB `theatrical` + runtime >=40 min + VN country. This is a proxy subset, not the complete commercial market. Lists up to 50 recent missing films.
- `revenue_recovery` new workflow mode, scheduled full sync and `revenue_live` include bounded recovery; schedules unchanged (07:00/19:00 full, 11:00/15:00/23:00 discovery). Export version 1.4.5.

## Install on Mac
```
cd ~/Downloads
unzip -o filmos_patch_v1.4.5.zip
cd filmos_patch_v1.4.5
bash install.sh
cd ~/Desktop/film_project
git status
python3 -m unittest discover -s tests
node tests/test_history_groups.js
git add revenue_recovery.py multi_revenue.py film_discovery.py export_json.py docs/app.js docs/index.html .github/workflows/film.yml tests/test_revenue_recovery.py UPGRADE_v1.4.5.md
git commit -m "FilmOS v1.4.5 - Revenue recovery and gap monitor"
git push origin main
```
Installer checks origin, checksums and conflicts before writing; backs up changed files in Downloads. No automatic push. To undo, restore the files from that backup and remove newly added patch files or use a Git revert after commit. Do not delete BOX_OFFICE or change IDs manually.

## Run after automatic push workflow completes
1. `revenue_recovery` 2024–2026
2. `boxoffice_backfill` 2024–2026 (process reopened BOV URLs)
3. `revenue_recovery` 2018–2023
4. `boxoffice_backfill` 2018–2023
5. `revenue_discovery` 2018–2026 if new candidate links remain.
Use one workflow at a time. Do not rerun the same zero-result job repeatedly before next_due; look at REVENUE_RECOVERY_145, DTP_DETAIL_145, MOJO_ANNUAL_145 in CRAWL_LOG. `reviewed` counts dated review rows, `recovered` counts evidence rows changed (may include review-only MOJO), `new_films` counts newly inserted revenue snapshots for previously missing films, `latest` is total distinct films with total VN revenue. `bov_reopened` counts queue changes, not revenue. `new_tmdb` and `new_local` count newly added film records, not revenue.

Permissions: keep existing opt-in flags. Enable DOANHTHUPHIM_ALLOWED, MOVEEK_ALLOWED, GALAXY_DISCOVERY_ALLOWED, CINEMATONE_ALLOWED, BOV_ALLOWED, TMDB_ALLOWED only where authorized. MOJO_ALLOWED optional and false/unset by default; annual data remains review only. Respect robots and 401/403/429/451. No new API keys.

## Validation and limitations
124 Python tests passed locally (107 previous + 17 recovery tests), 6 existing Node test scripts passed. Mocked end-to-end evidence recovery and no-overwrite tests, public text-pattern fixtures, no live APIs or real Sheets writes. No verified runtime result on actual GitHub runner. The source list and details may still return HTML shapes not handled; inspect logs. More coverage is a goal, not guaranteed. Some same-title and date conflicts still require manual review. This patch does not claim to repair every one of the 39 review rows or 150 BOV identity failures, nor does it import undated ranking totals or convert annual USD to lifetime VND. Existing dashboard history and Zalo remain unchanged in behavior except dashboard gap panel.
