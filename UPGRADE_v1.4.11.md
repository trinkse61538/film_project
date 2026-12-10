# FilmOS v1.4.11 — Revenue Expansion & Source Labels
Base: v1.4.10. No changes to Google Sheets schema, Worker, secrets, CNAME or existing live revenue logic.

## Changes
- Visible publisher below Nguồn ↗ in tables and expanded history; links remain clickable. Publisher from exact URL hostname, with safe hostname fallback; old/new BOV distinguished. Sort and search respect displayed source names; CSV keeps original URLs.
- `press_expansion` stages 19 historical press citations (2013–2021) only for existing matching Vietnamese films without revenue and without a pending/approved import. It does not approve or publish any records. `result` contains a review note; `import` overwrites result as before. `historical_press_1411.tsv` retains original notes. The date is the observation or article publication date, not necessarily the final lifetime date. Some sources disagree or have rounded values; review before approval. The 19 candidates were matched to the live FILMS / BOX_OFFICE_LATEST on 10 Dec 2026, but may be skipped if subsequent crawls fill a gap.
- Optional NEWS/RSS headline hunter: `PRESS_HUNTER_ALLOWED=true` enables a bounded-by-NEWS scan for explicitly quoted unique movie titles, explicit VN scope, cumulative cues, valid amount and publication date. It makes no extra network requests and creates pending entries only. NEWS is populated by the existing `RSS_ALLOWED` + `FEED_CONFIG` mechanism in the full sync. Choose publisher feeds from their official RSS directories only if permitted. It is not a general web search or a full article parser. With no NEWS records, it will add nothing beyond seeds. No new paid services required.
- `press_expansion` also runs after `revenue_completion` and during the daily full sync; live and film discovery schedules unchanged. Manual `press_expansion` does not fetch RSS itself; existing full sync refreshes NEWS when configured.

## Install
Download and unzip; run `bash install.sh` (repo `~/Desktop/film_project`). Check `git status` and run `python3 -m unittest discover -s tests` and `node tests/test_source_labels_1411.js`. Stage only files listed below, commit, push main.

```
git add docs/app.js docs/table-tools.js docs/style.css docs/index.html export_json.py press_expansion.py historical_press_1411.tsv .github/workflows/film.yml tests/test_press_expansion_1411.py tests/test_source_labels_1411.js UPGRADE_v1.4.11.md
git commit -m "FilmOS v1.4.11 - Revenue expansion and source labels"
git push origin main
```

Run workflow `press_expansion`, start 2013/end 2026. Review SOURCE_IMPORT (L = approval; M = result with review note). Check the linked article for identity, gross rather than producer share, cumulative period, VN scope, rights and date. For approximate or conflicting values, correct with evidence or leave pending/reject. Do not approve a row already covered by a newer or better source. Only approved rows are imported. Run `import`, then `revenue_completion` 2013–2026. Existing history is retained. Confirm `result=applied`, dashboard count and source labels.

Log: `PRESS_EXPANSION_1411 pending=...; known=...; rss_enabled=...; news_scanned=...`.

No live crawler or Google Sheets writes were performed in development. Browser adapter, Moveek fix, broad web search, lifecycle, and scheduler watchdog remain unchanged. Source names identify the linked publisher, not necessarily the original provider of the data quoted by the publisher.
