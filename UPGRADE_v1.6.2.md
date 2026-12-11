# FilmOS v1.6.2 — Reliable Live Data

Base: main v1.6.1, commit ca55309 as inspected on 11/12/2026. The two scheduled runs #131 and #132 were delayed. #132 had 16 eligible films, zero new revenue snapshots, 14 identity/total failures and 2 HTTP 404. GitHub Pages nevertheless deployed. This patch addresses those distinct issues, not guaranteed data availability. No secret, API license, Sheet schema, or chatbot Worker change. No automatic production push.

## 1. Install and validate

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.2.zip
cd filmos_patch_v1.6.2
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && \
node --check docs/app.js && \
node tests/test_executive_155.js && \
node tests/test_market_160.js && \
node tests/test_live_health_162.js && \
node tests/test_scheduler_162.mjs && \
node tests/test_analyst_152.mjs && git diff --check
```

Installer checks exact integration anchors and syntax before writing; backup is a sibling of the checkout. Optional alternate checkout path: `bash install.sh /path/to/film_project`. It intentionally stops if a local base file differs at an integration point. It does not edit credentials or existing tests. After all tests pass:

```bash
git add reliable_live.py bov_live.py live_priority.py export_json.py \
  docs/app.js docs/index.html docs/live-health.js .github/workflows/film.yml \
  tests/test_reliable_live_162.py tests/test_live_health_162.js tests/test_scheduler_162.mjs \
  scheduler/src/index.mjs scheduler/wrangler.toml UPGRADE_v1.6.2.md
git commit -m "FilmOS v1.6.2 - Reliable live data"
git push origin main
```

## 2. BOV public legacy detail

The public legacy pages for Mẹ Mìn and Con Mắt Thứ Ba show a generic `Doanh số` label. The public pricing page describes per-film total as a free viewing feature (not a grant of automated collection or redistribution rights). Sources checked 11/12/2026:
- https://v1.boxofficevietnam.com/movie/me-min-giao-keo-voi-quy/
- https://v1.boxofficevietnam.com/movie/con-mat-thu-ba/
- https://v1.boxofficevietnam.com/pricing-plan/

New legacy parser requires exact detail URL, visible film heading, unique amount, explicit known release date and unique VN film title/slug. Conflicting directors/country, duplicate titles, period labels, date filters and placeholder amounts rejected. Mẹ Mìn retains the narrowly curated existing title/date exception. No generic fuzzy matching and no overwrite of release dates. New BOV remains subject to robots and existing access controls. Source-level cooldown, HTTP 404 and access block are not bypassed. Only the previous legacy parser-mismatch state can be retried once by the improved parser; a new parser mismatch is then subject to the normal cooldown.

Default: generic legacy totals are staged in `SOURCE_IMPORT` using existing prefix `live161:`; prior Mẹ Mìn-only opt-in is retained. To automate all qualifying legacy detail totals, **only after confirming collection, publication rights, and the total interpretation with the provider**, set repository Actions variable `BOV_LEGACY_TOTAL_V162_ALLOWED=true`; existing `BOV_ALLOWED=true` must already be legitimately enabled. This creates `bov162v1:` snapshots with non-final verification label; six-hour dedup and decrease guard apply. It does not authorize any paid endpoints. If uncertain, leave false and manually review each pending row. No hardcoded new money values. Existing v1.6.1 dated press candidate remains available.

Alternative source fallback reuses stored linked verified/approved VND total evidence from enabled Cinematone, DTP or permitted press, only for active films and dated within the last seven days, newer than accepted revenue. Stages for human approval; no new external requests or inferred FX. Does not replace verified newer data or automatically merge films. It is not a complete new independent crawling service.

After deployment run `release_watch` and then `revenue_hot` (or `revenue_live`), leaving schedule_slot empty. Look in workflow Summary for Live data health, and CRAWL_LOG for `LIVE_HEALTH_162`. If generic/alternative source rows pending, review then approve and run `import`. Source cooldown and permission may still prevent fresh observations.

## 3. Honest live status

`LIVE_HEALTH_162` records status and number of newly written snapshots; new snapshot is not necessarily a changed amount. `success`, `partial`, `no_change`, `no_new`, `no_new_degraded` distinguish actual collection. GitHub job `Live data check (separate from deploy)` runs after successful deployment when live output exists. It fails on degraded or partial crawl while preserving the deployed site and data. A red run can therefore be intentionally a live-data alert, not a broken website. A green run with `no_new` may mean nothing due. Dashboard header shows last live check and latest actual recent-film BOV observation when available, not export timestamp. Export timestamp remains on hover and in data; manually imported historical rows cannot masquerade as fresh live observations.

## 4. Optional Cloudflare scheduler (separate Worker)

GitHub native cron stays active by default. The separate `scheduler/` Worker is **disabled by default** and does not modify the chatbot Worker. No guarantee of exact execution; Cloudflare invokes every 15 minutes and checks the eight existing VN slots, catching up within 90 minutes. Only one eligible dispatch per tick; checks queued/running workflows, durable slot ledger, lease and workflow concurrency mitigate duplicates. Ambiguous POST failures and explicit non-2xx results are not automatically retried; inspect logs and manually run if appropriate. Long delays beyond 90 minutes require manual catch-up. Native cron is standby, not an automatic failover.

Prerequisites: Cloudflare Workers account with Durable Objects access (check plan quotas); GitHub fine-grained personal access token limited to `trinkse61538/film_project`, **Actions: Read and write**, sensible expiration. Never commit or paste token into code/chat. Use interactive Wrangler secret input. Docs:
- https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event
- https://developers.cloudflare.com/workers/configuration/cron-triggers/
- https://developers.cloudflare.com/workers/configuration/secrets/
- https://developers.cloudflare.com/durable-objects/get-started/

After v1.6.2 workflow is deployed and current runs finish:

```bash
cd ~/Desktop/film_project/scheduler
npx wrangler login
npx wrangler deploy
npx wrangler secret put GITHUB_TOKEN
```

The config is disabled, so no duplicate dispatch yet. In GitHub repository Settings → Secrets and variables → Actions → Variables create `FILMOS_EXTERNAL_SCHEDULER=true`. This skips native scheduled jobs while preserving manual runs and pushes. Then enable the separate Worker:

```bash
npx wrangler deploy --var SCHEDULER_ENABLED:true
npx wrangler tail
```

Keep the override on future deploys or change `SCHEDULER_ENABLED` in the local Wrangler config intentionally. Observe `FilmOS scheduler ... 204` (or another 2xx API success); that is dispatch acceptance, not runner success. Confirm a `workflow_dispatch` run with the named mode and VN slot in GitHub. Native scheduled events may still appear as skipped; they do not crawl. To return to native GitHub cron, first deploy with `--var SCHEDULER_ENABLED:false`, then set `FILMOS_EXTERNAL_SCHEDULER=false` or delete that variable; manual dispatch with blank `schedule_slot` works throughout. Check token expiry, quotas and Worker logs periodically. No automatic external scheduler activation or secret creation by patch.

## 5. Verification and limitations

14 isolated Python tests with existing live_priority and local interface fixtures, 7 UI assertions, and scheduler tests with mocked GitHub/Durable Object storage passed. All changed-source anchors checked against main v1.6.1 via GitHub. Syntax checked for new files. Container could not clone repository (network/DNS); complete original test suite, live HTML from GitHub runner, real Sheets writes, Cloudflare deploy and end-to-end scheduling remain unverified. Full local tests in section 1 required. No data collection or new snapshot count promised. Source availability and authorized commercial use remain dependencies. Keep 30-day priority and historical flow unchanged.
