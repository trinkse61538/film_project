# FilmOS v1.4.1 – Zalo context hotfix

Fix overly broad follow-up detection that caused a new director query to reuse previous revenue context. Explicit references such as “liệt kê các phim trên” still inherit context. No crawler, database, credentials or AI quota changes. `/health` intentionally retains Worker v1.3.4 (entry point unchanged).

Run `bash install.sh`, then `cd ~/Desktop/film_project && node tests/test_revenue_query.mjs`. Commit only `worker/query.mjs tests/test_revenue_query.mjs UPGRADE_v1.4.1.md` and push. Deploy: `cd ~/Desktop/film_project/worker && npx wrangler deploy`. Send `/reset`, `/revenue`, then `liệt kê các film của đạo diễn Nguyễn Quang Dũng`. Test `/more` and `liệt kê các phim trên`.

Local mock tests only; no production deployment performed.
