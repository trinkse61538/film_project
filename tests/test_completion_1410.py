import os,unittest
from datetime import datetime,timezone
from copy import deepcopy
from unittest.mock import patch,Mock
from pathlib import Path
import revenue_completion as c
import bov_live as b
from revenue import Blocked
from schema import SCHEMA

CLOCK=datetime(2026,12,10,tzinfo=timezone.utc)
F=dict(film_id='tmdb:123',tmdb_id='123',title='Phim Thử',original_title='Phim Thử',release_year='2024',release_date_vn='2024-04-23',country='VN',director='Nguyễn A')
D=dict(id=123,title='Phim Thử',original_title='Phim Thử',release_date='2024-04-23',production_countries=[{'iso_3166_1':'VN'}],credits={'crew':[{'job':'Director','name':'Nguyễn A','id':1}],'cast':[]},release_dates={'results':[{'iso_3166_1':'VN','release_dates':[{'type':2,'release_date':'2024-04-23T00:00:00Z'},{'type':3,'release_date':'2024-04-30T00:00:00Z'}]}]})
E=dict(evidence_id='e1',title='Phim Thử',release_year='2024',release_date_vn='2024-04-30',source='CINEMATONE',source_url='https://cinematone.info/movies/profit/Phim-Thu.htm',as_of='2024-06-01',revenue_vnd='1000000000',scope='VN',revenue_period='total',status='review',reason='identity_unmatched')
class Completion(unittest.TestCase):
 def setUp(self):
  self.env=patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true','TMDB_ALLOWED':'false','DOANHTHUPHIM_ALLOWED':'false'});self.env.start();self.addCleanup(self.env.stop)
  self.data={'FILMS':[deepcopy(F)],'REVENUE_EVIDENCE':[deepcopy(E)]};self.calls=[]
  for mod in ('revenue_completion','coverage'):
   for fn,impl in [('read_rows',lambda b,n:deepcopy(self.data.get(n,[]))),('upsert',self.up)]:
    p=patch(mod+'.'+fn,impl);p.start();self.addCleanup(p.stop)
 def up(self,b,n,rows):
  k=SCHEMA[n][0];idx={r[k]:r for r in self.data.get(n,[])}
  for r in rows:idx.setdefault(r[k],{}).update(r)
  self.data[n]=list(idx.values());return len(rows)
 def fetch(self,path,**kw):
  self.calls.append(path);return deepcopy(D) if path=='movie/123' else {'results':[{'id':123,'title':'Phim Thử'}]}
 def test_alternate_theatrical_date(self):
  self.assertTrue(c.detail_match(E,D,F));self.assertFalse(c.detail_match({**E,'release_date_vn':'2024-04-29'},D,F))
 def test_country_director_and_scope(self):
  self.assertFalse(c.detail_match(E,{**D,'production_countries':[{'iso_3166_1':'US'}]},F));self.assertFalse(c.detail_match({**E,'director':'Khác'},D,F));self.assertFalse(c.suitable({**E,'scope':'world'},'2026-12-10'))
 def test_exclude_undated_qualified_rejected(self):
  for r in [{**E,'as_of':''},{**E,'reason':'qualified_amount_review'},{**E,'status':'rejected'},{**E,'revenue_period':'day'},{**E,'as_of':'2027-01-01'}]:self.assertFalse(c.suitable(r,'2026-12-10'))
 def test_resolve_and_idempotent(self):
  out=c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False);self.assertEqual(out['new_films'],1);self.assertEqual(self.calls,['movie/123']);self.assertEqual(self.data['FILMS'],[F]);self.assertEqual(self.data['BOX_OFFICE'][0]['revenue_vnd'],'1000000000');self.assertEqual(c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False)['new_films'],0);self.assertEqual(len(self.data['BOX_OFFICE']),1)
 def test_groups_dedup_and_conflict(self):
  self.data['REVENUE_EVIDENCE'] += [{**E,'evidence_id':'e2','revenue_vnd':'2000000000'}]
  out=c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False);self.assertEqual(out['new_films'],0);self.assertEqual(self.calls,['movie/123'])
 def test_ambiguous_catalogue(self):
  self.data['FILMS'].append({**F,'film_id':'tmdb:999','tmdb_id':'999'});out=c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False);self.assertEqual(out['ambiguous'],1);self.assertEqual(self.calls,[])
 def test_cooldown(self):
  self.data['REVENUE_EVIDENCE'][0]['release_date_vn']='2024-05-01';c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False);c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False);self.assertEqual(self.calls,['movie/123'])
 def test_new_profile_search(self):
  self.data['FILMS']=[];out=c.run(None,2024,2024,fetch=self.fetch,clock=CLOCK,stage=False);self.assertEqual(out['new_films'],1);self.assertEqual(out['new_profiles'],1)
 def test_pending_press_only(self):
  f={**F,'film_id':'tmdb:464003','tmdb_id':'464003','title':'Em Chưa 18','release_year':'2017','release_date_vn':'2017-04-28'};rows=c.stage_press([f],set(),[],2013,2017);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['approval'],'pending');self.assertFalse(c.stage_press([f],{f['film_id']},[],2013,2017));self.assertFalse(c.stage_press([f],set(),rows,2013,2017))
 def test_browser_not_used_if_robots_unavailable(self):
  with patch('bov_live.requests.Session') as fac,patch('bov_browser.render_detail') as render,patch.dict(os.environ,{'BOV_BROWSER_ALLOWED':'true'}):
   fac.return_value.get.return_value=Mock(status_code=200,headers={'Content-Type':'text/html'},text='<html>Đang tải</html>')
   with self.assertRaises(Blocked):b.NewFetcher()
   render.assert_not_called()
 def test_browser_only_permitted_loading(self):
  robots=Mock(status_code=200,headers={'Content-Type':'text/plain'},text='User-agent: *\nAllow: /')
  page=Mock(status_code=200,headers={'Content-Type':'text/html'},content='<p>Đang tải...</p>'.encode())
  with patch('bov_live.requests.Session') as fac,patch('bov_live.time.sleep'),patch('bov_browser.render_detail',return_value='<h1>Movie</h1>') as render,patch.dict(os.environ,{'BOV_BROWSER_ALLOWED':'true'}):
   fac.return_value.get.side_effect=[robots,page];self.assertEqual(b.NewFetcher()(b.NEW+'movie/test'),'<h1>Movie</h1>');render.assert_called_once()
 def test_browser_not_used_after_http_block(self):
  robots=Mock(status_code=200,headers={'Content-Type':'text/plain'},text='User-agent: *\nAllow: /');page=Mock(status_code=403)
  with patch('bov_live.requests.Session') as fac,patch('bov_live.time.sleep'),patch('bov_browser.render_detail') as render,patch.dict(os.environ,{'BOV_BROWSER_ALLOWED':'true'}):
   fac.return_value.get.side_effect=[robots,page]
   with self.assertRaises(Blocked):b.NewFetcher()(b.NEW+'movie/test')
   render.assert_not_called()
