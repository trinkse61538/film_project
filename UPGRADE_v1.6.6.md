# FilmOS v1.6.6 — Telegram Control Center

Requires v1.6.5 installed and pushed. No new secrets. Private-chat owner only; uses the existing bot token and numeric chat ID (positive private user ID). Does not require a public webhook. Do not share your bot token.

## Installation

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.6.zip
cd filmos_patch_v1.6.6
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && node --check scheduler/src/index.mjs && node tests/test_scheduler_162.mjs && node tests/test_operations_164.mjs && git diff --check
```

If tests pass:
```bash
git add telegram_control.py tests/test_telegram_166.py autonomous.py .github/workflows/film.yml scheduler/src/index.mjs scheduler/wrangler.toml export_json.py docs/index.html UPGRADE_v1.6.6.md
git commit -m "FilmOS v1.6.6 - Telegram control center"
git push origin main
```

GitHub Settings → Secrets and variables → Actions → Variables: add `FILMOS_TELEGRAM_CONTROL_ALLOWED=true`. Keep `FILMOS_REVIEW_TELEGRAM_ALLOWED=true` for notifications, and the existing secrets `FILMOS_TELEGRAM_BOT_TOKEN`, `FILMOS_TELEGRAM_CHAT_ID`. Keep all source permission flags as appropriate. No need to regenerate token. Bot must not be used by another polling process or webhook.

Send `/help` and `/pending` to your existing bot, then manually dispatch `telegram_control` (leave schedule_slot empty). The bot will handle queued messages. Try `/today`, `/top`, `/upcoming`, `/status`, `/report` next. These report the recorded dataset, not realtime daily box office. `/today`, `/top` and `/report` currently use the same recent 30-day summary.

After confirming manual mode, enable automatic polling:
```bash
cd ~/Desktop/film_project/scheduler
npx wrangler deploy --var SCHEDULER_ENABLED:true --var TELEGRAM_POLL_ENABLED:true
npx wrangler tail filmos-live-scheduler --format pretty
```

Cloudflare checks every 15 minutes. Regular crawl slots take precedence, and those workflows also handle incoming commands. Idle ticks may dispatch telegram_control, at most once per slot, using existing concurrency/ledger. Actual response can take longer than 15 minutes due to busy runners, API errors, or queue delays. Poll-only jobs skip full tests (run targeted tests), crawling and deploy unless decisions changed data. This can add up to about 96 workflow runs/day including existing scheduled slots; review Actions usage/limits. To stop extra polls, redeploy with `--var SCHEDULER_ENABLED:true --var TELEGRAM_POLL_ENABLED:false`; regular crawl jobs still process messages. To disable control completely set GitHub variable `FILMOS_TELEGRAM_CONTROL_ALLOWED=false`. Existing one-way notifications can remain enabled.

## Approval

`/pending` lists up to ten pending SOURCE_IMPORT revenue rows, near-release films first. It shows the amount, date, source and existing review note. Inspect the source and confirm permission and cumulative VN period before pressing Approve. Only compatible valid rows have an Approve button; Reject dismisses the candidate without deleting observations. A fingerprint binds the button to the exact candidate and its state. The bot checks the private chat and sender, current candidate, catalogue identity, scope, period, amount, date, source permission, and existing observations again. Stale, conflicting, decreasing or older observations are not imported. A successful approval writes the observation and updates the latest index, then marks the import applied. No duplicate writes on a repeat click. Identity/date conflicts, non-revenue imports, and other review queues stay in Sheets. The old digest links to this list when control is enabled. An already-sent digest is not changed retroactively.

The Sheets API and deployment are not a transaction: if deployment fails after a decision, use export_analysis to publish again. Avoid simultaneous manual edits to rows while processing a Telegram decision. No raw review details or Telegram credentials added to the public database. No live production test performed by patch author. Installer backs up changed files and checks anchors/syntax and targeted tests. Full repository and production testing remain operator tasks.
