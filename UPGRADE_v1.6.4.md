# FilmOS v1.6.4 — Operational Stability Hotfix

- Push: tests and read-only export of current Google Sheets, no historical/revenue crawler. Manual `sync` and schedules keep existing behavior.
- Cooldown-only runs report `cooldown` and a warning; actual source/parser errors still fail the independent live health job. Dashboard data and deploy are preserved. A cooldown check is not a successful data observation.
- One permission-transition retry for an eligible legacy BOV detail previously staged for review, only if the relevant opt-in is now true. Does not bypass source-wide cooldown, robots, HTTP or decrease review restrictions. Subsequent failures receive a new state and observe normal cooldown. No import is approved automatically.
- Stop test fixtures polluting job summary/output. Refuse normal live export if credentials or public-data permission absent, rather than publishing seed data.
- Cloudflare Worker logs heartbeat and outcome every cron event; observability persists logs subject to plan quotas/retention. Worker remains private, same token, same Durable Object/ledger and cron schedule. Redeploy with explicit enable flag.

See patch README for setup. No claim of successful production collection until verified via real workflow logs.
