import unittest,json,os
from unittest.mock import patch
from datetime import datetime,timezone
import revenue_gap as g
import revenue_recovery as r
import revenue
from enrich import key
from test_revenue_gap import BO,TT,URL,TIEC,B,T,STAMP

class URLMatchingTests(unittest.TestCase):
 def test_decorated_heading(self):
  h=BO.replace('Doanh thu phim Bố Già</h1>','Doanh thu phim Bố Già (2021): 427 tỷ đồng — DoanhThuPhim.vn</h1>')
  rows,reason=g.detail(h,URL);self.assertEqual(reason,'dated_domestic');self.assertEqual(rows[0]['title'],'Bố Già')
 def test_plain_heading(self):
  rows,reason=g.detail(BO.replace('Doanh thu phim Bố Già','Bố Già'),URL);self.assertEqual(reason,'dated_domestic')
 def test_year_slug(self):
  rows,_=g.detail(BO,URL+'-2021');self.assertTrue(rows);self.assertFalse(g.detail(BO,URL+'-2020')[0])
 def test_sequel_not_same(self):
  self.assertFalse(g.detail(BO,URL+'-2')[0]);self.assertFalse(g.slug_matches('https://doanhthuphim.vn/phim/lat-mat-8','Lật Mặt 7',2025))
 def test_og_fallback(self):
  h=f'<link rel="canonical" href="{URL}"><meta property="og:title" content="Bố Già (2021) - Doanh Thu Phim">'+BO.replace('Doanh thu phim Bố Già','Thông tin phim')
  rows,reason=g.detail(h,URL);self.assertEqual(reason,'dated_domestic');self.assertIn('meta',rows[0]['method'])
 def test_jsonld_fallback(self):
  h='<script type="application/ld+json">'+json.dumps({'@type':'Movie','name':'Bố Già (2021)','url':URL})+'</script>'+BO.replace('Doanh thu phim Bố Già','Thông tin phim')
  rows,reason=g.detail(h,URL);self.assertEqual(reason,'dated_domestic');self.assertIn('jsonld',rows[0]['method'])
 def test_conflicting_canonical(self):
  self.assertEqual(g.detail(f'<link rel="canonical" href="{TIEC}">'+BO,URL)[1],'canonical_url_conflict')
 def test_title_conflict_not_overridden(self):
  h=f'<link rel="canonical" href="{URL}"><meta property="og:title" content="Bố Già (2021)">'+BO.replace('Doanh thu phim Bố Già','Doanh thu phim Tiệc Trăng Máu')
  self.assertFalse(g.detail(h,URL)[0])
 def test_url_alone_not_proof(self):
  self.assertFalse(g.detail('<h1>Thông tin phim</h1><p>427 tỷ đồng</p>',URL)[0])
 def test_alias_priority(self):
  f={**B,'title':'Heo Năm Móng','release_date_vn':'2026-01-01','release_year':'2026'};u='https://doanhthuphim.vn/phim/heo-5-mong';jobs,_=g.select({u:{}},[f],set(),{},2026,2026,STAMP,1);self.assertEqual(jobs[0][0],0)
  index=revenue.slug_index([f]);self.assertEqual(revenue.candidate_ids('https://v1.boxofficevietnam.com/movie/heo-5-mong/',index),{f['film_id']})
 def test_selective_retry(self):
  prev={'next_due':'2026-12-16T00:00:00+00:00','result':'heading_slug_unconfirmed'};s={'gap-dtp:'+key(URL):prev};jobs,stats=g.select({URL:{}},[B],set(),s,2018,2023,STAMP,25);self.assertEqual(stats['parser_retry_eligible'],1);self.assertEqual(len(jobs),1)
  s[jobs[0][5]]=prev;self.assertFalse(g.select({URL:{}},[B],set(),s,2018,2023,STAMP,25)[0])
  for status in ('HTTP 403','HTTP 429','HTTP 404','robots disallows URL'):
   self.assertFalse(g.select({URL:{}},[B],set(),{'gap-dtp:'+key(URL):{**prev,'result':status}},2018,2023,STAMP,25)[0])
 def test_known_foreign_not_prioritized(self):
  f={**B,'country':'US'};jobs,stats=g.select({URL:{}},[f],set(),{},2018,2023,STAMP,25);self.assertFalse(jobs);self.assertEqual(stats['foreign_known'],1)
 def test_diagnostics(self):
  d=g.diagnostics(BO,URL);self.assertEqual(d['slug'],'bo gia');self.assertEqual(len(d['sha256']),16);self.assertEqual(d['h1'],['Doanh thu phim Bố Già'])
 def test_conflict_monitor_does_not_merge(self):
  e=dict(film_id=B['film_id'],source='DOANHTHUPHIM',source_url=URL,as_of='2021-04-10',revenue_vnd='427000000000',scope='VN',revenue_period='total',status='verified')
  old={**e,'source_url':'https://v1.boxofficevietnam.com/movie/bo-gia/','revenue_vnd':'400000000000'}
  with patch.dict(os.environ,{'DOANHTHUPHIM_ALLOWED':'true'}):
   c=r.conflict_counts([e,{**e,'as_of':'2021-04-11'}],[old]);self.assertEqual(c['same_date_disagreement'],1);self.assertEqual(c['different_date_difference'],1)
  self.assertEqual(old['revenue_vnd'],'400000000000')
 def test_multi_candidate_needs_identity(self):
  rows,_=g.detail(BO,URL);self.assertIsNone(r.matching(rows[0],[B,{**B,'film_id':'other'}])[0])

if __name__=='__main__':unittest.main()
