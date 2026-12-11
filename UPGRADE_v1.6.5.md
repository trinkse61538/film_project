# FilmOS v1.6.5 — Autonomous Data Pipeline

Requires v1.6.4. No new Google Sheets tabs, no Cloudflare redeploy, no new dependencies. This patch does not change crawler permissions, scheduler, or production records during installation.

## Configure

GitHub repository Settings → Secrets and variables → Actions → Variables:

- `FILMOS_AUTO_APPROVAL_ALLOWED=true` enables autonomous ingestion and importing previously human-approved rows during scheduled sync/release_watch/revenue_hot/revenue_live (and manual import). Default off. Enable only after confirming source permissions and the policy below.
- `FILMOS_PUBLIC_REVIEW_COUNT_ALLOWED=true` optionally exports two aggregate counts in the public JSON and shows them under Chất lượng. Default off. No private candidate details or spreadsheet URLs are exported.
- `FILMOS_REVIEW_TELEGRAM_ALLOWED=true` optionally sends a private review digest. Default off. Add the two secrets below; do not use Variables for credentials.

Keep existing source `*_ALLOWED` flags unchanged unless you have permission. Existing BOV rules and cooldown remain intact. No automatic approval by AI or by hostname count alone.

## Automatic rules

- Existing BOV and metadata validation remain unchanged.
- New fallback: recent VN release (±30 days), dated observation within last 7 days, not before release, total VN integer VND, exact linked title/year/release date, permitted source and host. Reuse already-approved evidence or verified DoanhThuPhim evidence with the existing explicit dated cumulative method and publisher. No automatic conversion from USD, inferred date, press-only rounded reports, or unknown period. No new network collection from secondary sources; uses existing REVENUE_EVIDENCE.
- A newer existing observation, same-day existing observation, rejected same-source/date decision, conflicting same-day evidence or pending amount, or decrease prevents automatic insertion. Conflicts are queued privately. Never overwrite a historical snapshot in the autonomous path.
- A pending SOURCE_IMPORT row may be closed automatically only when an identical verified observation (film/date/value/source) already exists. The existing human-approved importer runs automatically when enabled. Its existing behavior for manual approvals is unchanged.
- No claim of source independence from different websites alone. Ambiguous press evidence is not auto-approved. Normal discovery still retries unresolved records; this patch does not add a new external research crawler.

## Review workflow

Each successful operational crawl (sync, release_watch, revenue_hot, revenue_live, import) runs the review digest before export. GitHub Actions → run → build summary → FilmOS exception review shows aggregate counts and a warning when urgent items exist. UI-only push/export stays read-only. If a crawl fails before the digest, inspect the failing step; the digest is not guaranteed to run on failed crawls.

- SOURCE_IMPORT: inspect source, date, scope, amount and period. Set approval to approved or rejected. Approved rows are imported on next operational run when enabled, or run mode import manually. An approved row with result `review:` requires correction.
- REVIEW_QUEUE: investigate the specific identity or revenue conflict; do not mass-approve. Resolve via the existing mapping/import process or dismiss after investigation; change status to resolved only after resolution (this removes it from the digest, not a revenue write).
- FILM_DISCOVERY: review title/date conflicts against trusted source. Use the existing discovery/metadata correction process; changing a status alone is not a metadata update.
- Counts refer to records, not unique films. Unknown-date and historical items are counted but are not urgent. Existing unresolved rows may appear on the first digest. No new published revenue is claimed until a real observation is written.

## Optional private Telegram notifications

1. Create a bot via Telegram @BotFather and start a direct conversation with it. Do not add it to a public group.
2. Retrieve your own numeric chat ID using Telegram Bot API getUpdates after sending your bot a message. Run locally and keep the token out of shell history/logs; see README for a small prompt-based helper.
3. Add GitHub Actions repository Secrets `FILMOS_TELEGRAM_BOT_TOKEN` and `FILMOS_TELEGRAM_CHAT_ID`. Add Variable `FILMOS_REVIEW_TELEGRAM_ALLOWED=true` to explicitly opt in to sending review titles/reasons and the Sheets link to that private chat.
4. Run release_watch or revenue_hot. A message is sent only if urgent review items exist. Same item IDs are suppressed for the same VN calendar day after successful delivery; a changed list can send another message, and unresolved items may repeat the next day. Delivery errors are logged without credentials; retries on later runs are possible. No push notification is sent without configuration. GitHub summary works regardless.

## Installation and rollback

Run install.sh (default ~/Desktop/film_project; optional repository path as argument). Installer checks exact anchors, syntax, runs isolated tests and saves original modified files in a sibling backup folder. Run the full repo test suite before commit. To disable autonomous writes set FILMOS_AUTO_APPROVAL_ALLOWED=false; to disable Telegram set FILMOS_REVIEW_TELEGRAM_ALLOWED=false. Set public review count false to remove on next export. Reverting code does not remove already written records; investigate records by snapshot_id prefix auto165:. Do not delete history blindly.
