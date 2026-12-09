# FilmOS v1.3.5 – Revenue Redirect Hotfix

Base: v1.3.4 revenue.py (Git blob 32ff2ac3c21e256e1b7d5d35b18631996c794983). No sheet schema or Worker changes. Existing observations remain intact.

- Follow up to 3 normal HTTPS redirects on the same BOV legacy host, within the same public route type; check robots at every hop. Never follow login, cross-host, query or other unrelated redirects. HTTP 401/403/429/451 still stop the run. Other redirect errors defer only the affected URL.
- New canonical URLs are mapped once; legacy 301/302/307/308 retry rows may be reconsidered once. Preserve existing mapped URL identity and observations.
- Add publicly discoverable movie URL candidates, parse spaces around date separators, accept a maximum one-day discrepancy only with exact title, same year, matching director, and archive membership or explicit VN country. Conflicts remain in review. No assumption that a URL or total is valid until checked.
- Log attempted, redirects, aliases, latest. Keep the existing 100-request cap and robots rate limits.

Install: unzip in Downloads, cd filmos_patch_v1.3.5, bash install.sh. Review git status, then git add revenue.py tests/test_revenue_redirect.py UPGRADE_v1.3.5.md; git commit -m "FilmOS v1.3.5 - Revenue redirect hotfix"; git push origin main.

After sync, run boxoffice_backfill 2019–2026 once. Check CRAWL_LOG BOV_REVENUE_135 and BOX_OFFICE_LATEST. No Worker redeploy needed. Do not run multiple jobs simultaneously. BOV_ALLOWED=true only where authorized. Public page access is not a license to republish. No paid service added.

Tested 68 Python tests against reconstructed v1.3.4 source, including 10 new redirect and matching tests, no live API access or writes. No guaranteed revenue coverage. The BOV category and exact public pages were consulted via web; actual redirect destination for the user's 301 was not independently retrieved. Source links include https://v1.boxofficevietnam.com/movie/tai/ and https://v1.boxofficevietnam.com/movie/me-min-giao-keo-voi-quy/.
