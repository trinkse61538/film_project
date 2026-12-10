import unittest
from datetime import datetime,timezone
from revenue_analyst_export import public_evidence,lifecycle_states

class AnalysisExport(unittest.TestCase):
    def setUp(self):
        self.films=[dict(film_id='a',country='VN',release_date_vn='2020-01-01'),dict(film_id='b',country='VN',release_date_vn='2026-12-01')]
        self.row=dict(evidence_id='e',film_id='a',source_url='https://example.com/a',as_of='2020-02-01',revenue_vnd='123456',scope='VN',revenue_period='total',status='verified',currency='VND',captured_at='2026-12-10T01:00:00Z',reason='internal review',notes='private')
    def test_export_minimal(self):
        result=public_evidence([self.row],self.films)
        self.assertEqual(len(result),1);self.assertNotIn('reason',result[0]);self.assertNotIn('notes',result[0]);self.assertEqual(result[0]['revenue_vnd'],'123456')
    def test_reject_invalid(self):
        for patch in [dict(status='review'),dict(status='pending'),dict(film_id='missing'),dict(scope='world'),dict(revenue_period='daily'),dict(currency='USD'),dict(revenue_vnd=''),dict(revenue_vnd='-1'),dict(revenue_vnd='9007199254740992'),dict(revenue_vnd='12.1'),dict(as_of='2026-02-30'),dict(source_url='javascript:alert(1)'),dict(source_url='https://user:pass@example.com')]:
            with self.subTest(patch=patch):self.assertEqual(public_evidence([{**self.row,**patch}],self.films),[])
    def test_zero(self):self.assertEqual(len(public_evidence([{**self.row,'revenue_vnd':'0'}],self.films)),1)
    def test_lifecycle(self):
        now=datetime(2026,12,10,tzinfo=timezone.utc)
        snap={**self.row,'snapshot_id':'s','revenue_vnd':'123456'}
        controls=[dict(film_id='a',decision='approved_final',snapshot_id='s',release_date_vn='2020-01-01',final_evidence_url='https://example.com/final',notes='private')]
        self.assertEqual(lifecycle_states(self.films,[snap],controls,now),[{'film_id':'a','status':'final_locked'},{'film_id':'b','status':'live_candidate'}])
        controls[0]['snapshot_id']='wrong';self.assertEqual(lifecycle_states(self.films,[snap],controls,now)[0]['status'],'historical_covered')
if __name__=='__main__':unittest.main()
