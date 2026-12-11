# FilmOS v1.6.7.4 — Canonical Project Titles

Target: repository `trinkse61538/film_project`, v1.6.7.3, main (checked commit 10c52eba460a701f9251eddf46943b59704ee0b1).

## Scope
- Logical deduplication of upcoming projects: canonical stable Film ID, TMDB title/original title, normalized whitespace/Unicode/case/punctuation, and explicitly scoped title aliases.
- Two observed cross-source aliases are included: `Loạn Thế: Nghĩa Khí Anh Hùng` → `tmdb:1714304` (Loạn Thế), and `Thám Tử Kiên 2: Lời Nguyền Hoàng Kim` → `tmdb:1748399` (Thám tử Kiên: Lời nguyền Hoàng kim). The mapping is restricted to the observed Moveek detail URL, a matching canonical Vietnamese film, and date corroboration. Different explicit film IDs, unresolved collision, rejected/review/candidate rows and inactive/stale source evidence do not authorize merging. No arbitrary suffix/number stripping or fuzzy merging. The first Thám Tử Kiên film is separate.
- Alternate titles and identity note are exported only for the upcoming-project projection and are searchable through the existing table filter. The current official FILMS date wins when a scoped alias has a conflicting date; source evidence remains intact and the UI flags the difference. Existing general date conflict logic remains.
- Preserve FILMS, TMDB IDs, revenues, credits, raw source rows, manual decisions and existing Sheet synchronization. No physical row deletion, mass relinking or migration. The alias rules are in `project_aliases.py`; this release does not automatically infer arbitrary new cross-title aliases.
- Retain existing crawl schedule, source permissions, Telegram, and reporting. Remove the Tin tức navigation if it is still present, as requested previously; NEWS/RSS source data remains unchanged.

## Install
```bash
cd ~/Downloads
unzip -o filmos_patch_v1.6.7.4.zip
cd filmos_patch_v1.6.7.4
bash install.sh
cd ~/Desktop/film_project
python3 -m unittest discover -s tests && node --check docs/app.js && git diff --check
```
Only commit if the tests pass. The installer checks exact source anchors before writing, runs the targeted test suite, validates JS syntax and backs up changed existing files beside the checkout. A failed anchor/test stops installation before writing. To use another checkout: `bash install.sh /path/to/film_project`.

```bash
git add project_aliases.py upcoming_intelligence.py export_json.py docs/app.js docs/index.html tests/test_alias_1674.py UPGRADE_v1.6.7.4.md
git commit -m "FilmOS v1.6.7.4 - Canonical project titles"
git push origin main
```

The existing push workflow exports/deploys the projection. No new variable, secret, cron or Worker deployment. For normal production observation, keep existing scheduler and source variables enabled. If push export succeeds, there is no need to manually trigger another discovery immediately. On the next release_watch, inspect `ALIAS1674 raw_visible=...; canonical_visible=...; resolved=...; aliases=...; date_conflicts=...` and `UPCOMING1671`. `resolved` counts observations, not distinct removed films. The two confirmed duplicate pairs could reduce 45 to 43 if no other changes have occurred; the actual number depends on live source data and eligibility. A lower deduplicated count is not data loss. Keep all evidence; compare actual published projects after scheduled runs over 2–3 days (13–14 December 2026).

## Checks
101 targeted tests passed using the prior patch-source test fixture: 16 new and 85 existing tests. Installer was separately exercised on a simulated v1.6.7.3 checkout. Exact replacement anchors checked against the GitHub main source. Full repository and production crawler were not executed here. The live workflow will run the full test suite. This patch does not solve unlinked projects automatically becoming formal FILMS entries or all possible title aliases.
