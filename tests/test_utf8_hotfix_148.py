"""Response-byte regression for the mojibake observed in Actions run #84.
Network is mocked; no claim of fetching the live raw response.
"""
import unittest
from unittest.mock import patch
import requests
import multi_revenue as m
import revenue_gap as g
from enrich import key
from test_revenue_gap import BO, TT, DIR, URL, TIEC, B, T, STAMP


def response(url, body, encoding='ISO-8859-1', status=200, content_type='text/html'):
    r = requests.Response()
    r.url = url
    r.status_code = status
    r.headers['Content-Type'] = content_type
    r.encoding = encoding
    r._content = body.encode('utf-8') if isinstance(body, str) else body
    return r


def mocked_fetch(pages):
    fetch = m.Fetcher('DOANHTHUPHIM')
    def get(url, delay):
        if url.endswith('/robots.txt'):
            return response(url, 'User-agent: *\nDisallow:\n', content_type='text/plain')
        return pages[url] if url in pages else response(url, "<h1>Not found</h1>", status=404)
    fetch.get = get
    return fetch


class UTF8Tests(unittest.TestCase):
    def test_reproduce_exact_mojibake_from_runner(self):
        html = '<h1>Doanh thu phim Công Tử Bạc Liêu</h1><p>36 tỷ đồng</p>'
        r = response(URL, html)
        self.assertIn('CÃ´ng Tá»', r.text)
        self.assertEqual(m.decode_dtp_html(r), html)

    def test_decode_utf8_bom(self):
        self.assertEqual(m.decode_dtp_html(response(URL, b'\xef\xbb\xbf'+BO.encode('utf-8'))), BO)

    def test_explicit_correct_utf8(self):
        self.assertEqual(m.decode_dtp_html(response(URL, BO, 'utf-8')), BO)

    def test_bad_bytes_fail_closed(self):
        with self.assertRaisesRegex(m.PageError, 'dtp_invalid_utf8'):
            m.decode_dtp_html(response(URL, b'<h1>\xff\xfe</h1>'))

    def test_double_encoded_not_guessed(self):
        with self.assertRaisesRegex(m.PageError, 'dtp_mojibake_after_utf8'):
            m.decode_dtp_html(response(URL, BO.encode('utf-8').decode('latin1')))

    def test_actual_fetcher_bytes_to_directory_and_detail(self):
        f = mocked_fetch({m.DTP:response(m.DTP,DIR), URL:response(URL,BO), TIEC:response(TIEC,TT)})
        links, rows = g.directory(f(m.DTP))
        self.assertEqual(len(rows),2)
        result, reason = g.detail(f(URL),URL,links[URL])
        self.assertEqual(reason,'dated_domestic')
        self.assertEqual(result[0]['revenue_vnd'],'427000000000')
        self.assertEqual(g.detail(f(TIEC),TIEC,links[TIEC])[0][0]['scope'],'VN')

    def test_http_blocks_unchanged(self):
        for status in (401,403,429,451):
            with self.subTest(status=status), self.assertRaises(m.SourceStop):
                mocked_fetch({URL:response(URL,BO,status=status)})(URL)
        with self.assertRaisesRegex(m.PageError, 'HTTP 404'):
            mocked_fetch({URL:response(URL,BO,status=404)})(URL)

    def test_retry_147_once(self):
        old={'result':'heading_slug_unconfirmed','next_due':'2026-12-16T00:00:00+00:00'}
        state={'gap147-dtp:'+key(URL):old}
        jobs,stats=g.select({URL:{}},[B],set(),state,2018,2023,STAMP,25)
        self.assertEqual(stats['parser_retry_eligible'],1)
        self.assertEqual(jobs[0][5],'gap148-dtp:'+key(URL))
        state[jobs[0][5]]=old
        self.assertFalse(g.select({URL:{}},[B],set(),state,2018,2023,STAMP,25)[0])

    def test_access_cooldown_all_versions(self):
        for prefix in ('recovery-dtp:','gap-dtp:','gap147-dtp:','gap148-dtp:'):
            for reason in ('HTTP 401','HTTP 403','HTTP 404','HTTP 429','HTTP 451','robots disallows URL'):
                state={'gap147-dtp:'+key(URL):{'result':'heading_slug_unconfirmed','next_due':'2026-12-16'}}
                state[prefix+key(URL)]={'result':reason,'next_due':'2026-12-16'}
                with self.subTest(prefix=prefix, reason=reason):
                    self.assertFalse(g.select({URL:{}},[B],set(),state,2018,2023,STAMP,25)[0])

    def test_known_films_not_reopened(self):
        state={'gap147-dtp:'+key(URL):{'result':'heading_slug_unconfirmed','next_due':'2026-12-16'}}
        self.assertFalse(g.select({URL:{}},[B],{B['film_id']},state,2018,2023,STAMP,25)[0])

    def test_mocked_full_pipeline_recovery_idempotent(self):
        # Reuse the in-memory Sheets harness, not its inherited test cases.
        from test_revenue_gap import GapFlow
        flow=GapFlow(methodName='test_existing_revenue_not_overwritten')
        try:
            flow.setUp()
            flow.data['REVENUE_DISCOVERY_STATE']=[{'state_id':'gap147-dtp:'+key(URL),'url':URL,'result':'heading_slug_unconfirmed','next_due':'2026-12-16'}]
            f=mocked_fetch({m.DTP:response(m.DTP,DIR),URL:response(URL,BO),TIEC:response(TIEC,TT)})
            self.assertEqual(flow.run_gap(f,2),2)
            self.assertEqual(len(flow.data['BOX_OFFICE']),2)
            self.assertEqual(flow.run_gap(f,2),0)
            self.assertEqual(len(flow.data['BOX_OFFICE']),2)
        finally:
            flow.doCleanups()

if __name__=='__main__': unittest.main()
