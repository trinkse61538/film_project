# FilmOS v1.5.3 — Revenue Expansion 300

Base: v1.5.2. This patch adds 28 sourced press candidates and a bounded targeted Cinematone adapter (12 candidate URLs, some overlap with press; not 12 guaranteed additional films). It does not modify the Worker, existing BOX_OFFICE records, crawler schedules, or Google Sheets schema. No new paid services are required. The target of 300 is not a guarantee; all new candidates require approval.

## Install

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.5.3.zip
cd filmos_patch_v1.5.3
bash install.sh
cd ~/Desktop/film_project
python3 -m pip install -r requirements.txt && python3 -m unittest discover -s tests && node tests/test_analyst_152.mjs
```

Only after successful tests:

```sh
git add revenue_expand.py historical_press_153.tsv cine_targets_153.tsv \
  tests/test_revenue_expand_153.py export_json.py docs/index.html \
  .github/workflows/film.yml UPGRADE_v1.5.3.md
git commit -m "FilmOS v1.5.3 - Revenue expansion 300"
git push origin main
```

Wait for the GitHub Actions run to finish before manually triggering a mode. The normal historical sync (08:37 Vietnam time) and push sync now stage the local press candidates and create the research queue; direct URL requests are manual-only in `revenue_expand` to avoid stacking extra crawler traffic after the ordinary daily scan.

## Workflow

1. Run `revenue_expand` (start_year 2013, end_year 2026). The direct Cinematone adapter is optional, only if `CINEMATONE_ALLOWED=true` and automated retrieval/use is permitted. The bundled press data does not require the flag.
2. Open `SOURCE_IMPORT`, locate `press153:` or `cine153:` rows. Check each source link, observation date, scope VN, cumulative gross vs period-only sales, approximate amounts and source use rights. If appropriate, set `approval=approved`. Do not bulk approve questionable entries. Keep original source notes from `historical_press_153.tsv`; import processing normally changes `result` to `applied`.
3. Run `import`, then `revenue_completion` for 2013–2026 to refresh BOX_OFFICE_LATEST. The dashboard export recomputes the latest representative revenue from BOX_OFFICE.
4. Check workflow Summary for the prioritized manual research list (up to 100 titles), and `CRAWL_LOG` for `REVENUE_EXPAND_153`. Only real distinct films with accepted records count toward 300. Review rows, search links and targeted URLs are not imported revenue.

## Scope and safeguards

- `historical_press_153.tsv`: source URLs, values in integer VND, dates and review notes. Some values are rounded, partial cumulative milestones or conflicting reports; not automatically final gross. 28 unique IDs checked against the live catalogue and absence from latest revenue on 2026-12-10.
- `cine_targets_153.tsv`: direct/derived public-page candidates, not guaranteed accessible. Manual mode attempts at most 8 target pages per run, with a separate HTTP request budget, source opt-in and existing robots checks. On source block stop the new scan and hold its retries for 7 days; also respect recent stop logs from the old scan. Per-URL cooldown 7 days. No paywall, login or robots bypass. Legacy parser requires explicit cumulative wording, USD unit, VN column, source FX, date and unique matched title/year/VN date. New-template parser retains existing rules; every result remains pending.
- No automatic overwrites of approved/rejected rows or existing revenue by this expansion module. Existing scheduled import behaviour is unchanged. All pending rows require manual source review before approval.
- `REVENUE_EXPAND_153` log: `press_pending`, `cine_pending`, `attempted`, `blocked`, `cooldown`, `source_cooldown`, `missing_research_queue`, `latest`, `target_remaining`.
- `export_json.py` and `docs/index.html` version 1.5.3; Worker remains v1.5.2 intentionally, no redeploy required. No new variables required.
- Offline tests: 239 Python, 10 JS suites. Live GitHub Actions, actual Google Sheets write, source access from runner not verified in this patch build.
