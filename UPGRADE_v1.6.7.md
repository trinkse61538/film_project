# FilmOS 1.6.7 — Daily Market Briefing

Prerequisite: v1.6.6 on main and local checkout. Keep existing Telegram bot, polling, Cloudflare Worker, Sheets schema, source permissions and variables unchanged. The installer backs up modified files and checks anchors/tests before writing. No credentials are packaged.

## Install

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.7.zip
cd filmos_patch_v1.6.7
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && git diff --check
```

If tests pass:

```bash
git add daily_briefing.py tests/test_briefing_167.py .github/workflows/film.yml export_json.py docs/index.html UPGRADE_v1.6.7.md
git commit -m "FilmOS v1.6.7 - Daily market briefing"
git push origin main
```

## Enable

Add repository Actions variable `FILMOS_DAILY_BRIEFING_ALLOWED=true`. Existing secrets `FILMOS_TELEGRAM_BOT_TOKEN`, `FILMOS_TELEGRAM_CHAT_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON` are reused. Only use a private numeric positive chat ID for the owner. Existing Telegram control/review variables remain unchanged. No redeploy of Cloudflare needed.

## Test

In Actions > FilmOS - Crawl and Dashboard > Run workflow, choose `daily_briefing`, branch main, leave schedule_slot blank. Sends today's report immediately, if not already sent or ambiguously attempted. No crawl, no dashboard deployment, no getUpdates or approval. Workflow summary/log has `BRIEF167 sent` (success), `already_sent` (daily dedupe), `retry` (Telegram explicit rejection, try after next_due), `retry_later`, `missing_config`, `failed`, `uncertain`, `already_sending`, `already_uncertain`. If the variable is off, the step is skipped. Do not share token or private state. The test is a real report for that date, so auto won't send it again today.

## Automatic delivery

Existing scheduled/poll workflows run a guarded briefing step after data sync/control/review. Automatic window 08:00–12:00 Vietnam time. First eligible workflow reaching the step in that window sends a report. The 07:17 update can be delayed, and 08:00 is a target, not guaranteed. The 08:37 sync is a fallback if it reaches the step before noon. No extra scheduled workflows. If all fail or miss window, use manual mode; next day operates independently.

Report scope: Vietnamese-produced films (country code VN), domestic release dates within 30 days inclusive, one latest accepted VN total observation per film after release, dated and timestamped not in future. Missing revenue is not zero. Titles with conflicting amounts at identical timestamps are excluded. A daily date comparison is only between adjacent observation dates from the exact same source URL, non-decreasing, latest today/yesterday. Not exact 24h sales or market totals. The report includes dates and coverage, top 5, top 3 comparable differences, releases in last 7 days, next 30 days and private exception counts. Upcoming dates are provisional. No fabricated data or new crawler.

## Delivery safety

The existing workflow concurrency group serializes Sheets writes. State is saved in private `REVENUE_DISCOVERY_STATE` with `state_id=brief167:YYYY-MM-DD`. Mark `sending` before network attempt; `sent` only on confirmed Telegram success. An ambiguous HTTP/timeout/crash is left uncertain/sending, never automatically retried for that day to avoid duplicate delivery. If needed, check Telegram first and manually reset that day's state row result to `retry` only after confirming non-delivery and no workflow running; set next_due to a past ISO timestamp. A confirmed Telegram rejection may retry after next_due in an eligible workflow. No review decisions are modified. To disable set `FILMOS_DAILY_BRIEFING_ALLOWED=false`.

## Verification / limitations

21 isolated Python tests on simulated data; installer compiles modified Python and reruns briefing tests before writes. Workflow integration anchors checked against main v1.6.6. Not executed with production Google Sheets or Telegram. Full repository tests must be run locally/CI. Existing polling interval and quota implications are unchanged. No new bot commands or webhook.
