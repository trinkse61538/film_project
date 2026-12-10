import unittest
from datetime import datetime,timezone
from unittest.mock import patch
import revenue_expand as x
import multi_revenue as m
F=dict(film_id='tmdb:390388',title='Hương Ga',original_title='Hương Ga',release_year='2014',release_date_vn='2014-10-31',country='VN')
G=dict(film_id='tmdb:1151711',title='Live: Phát Trực Tiếp',original_title='Live',release_year='2023',release_date_vn='2023-09-22',country='VN')
U='https://cinematone.info/movies/profit/Live-Movie-2023.htm'
NOW=datetime(2026,12,10,7,0,tzinfo=timezone.utc)
HTML='''<a href="/movies/profit/Live-Movie-2023.htm">Live (2023)</a><p>Ngày khởi chiếu tại Việt Nam</p><p>22/09/2023</p><p>Đơn vị tiền tệ USD. Doanh thu bao gồm tất cả các lần phát hành.</p><table><tr><th>Cập nhật</th><th>Nội địa</th><th>Việt Nam</th><th>Tổng</th><th>Tuần</th><th>Tỷ giá</th></tr><tr><td>03/10/2023</td><td>9m</td><td>82,67 nghìn</td><td>10m</td><td>1</td><td>24.385</td></tr></table>'''
class RevenueExpansion(unittest.TestCase):
 def test_seed_pending(self):
  r=x.seed_rows([F],set(),2013,2026,'2026-12-10');self.assertEqual(len(r),1);self.assertEqual(r[0]['approval'],'pending');self.assertEqual(r[0]['value'],'80000000000')
 def test_seed_safety(self):
  for f in [{**F,'country':'US'},{**F,'title':'Khác','original_title':''},{**F,'release_date_vn':'2020-01-01'}]:self.assertFalse(x.seed_rows([f],set(),2013,2026,'2026-12-10'))
  self.assertFalse(x.seed_rows([F],{F['film_id']},2013,2026,'2026-12-10'))
 def test_source(self):
  self.assertTrue(x.source_ok('https://znews.vn/article'));self.assertFalse(x.source_ok('https://znews.vn.evil.test/article'));self.assertFalse(x.source_ok('https://znews.vn@evil.test/article'))
 def test_pending_idempotent(self):
  r=x.seed_rows([F],set(),2013,2026,'2026-12-10')[0]
  self.assertEqual(len(x.select_pending([r,r],[],set())),1)
  for a in ['approved','pending','rejected']:self.assertFalse(x.select_pending([r],[{**r,'approval':a}],set()))
 def test_legacy(self):
  r=x.legacy_cine(HTML,U,'2026-12-10');self.assertEqual(len(r),1);self.assertEqual(r[0]['revenue_vnd'],str(82670*24385));self.assertEqual(r[0]['as_of'],'2023-10-03')
 def test_legacy_reject(self):
  for h in [HTML.replace('Việt Nam</th>','Toàn cầu</th>'),HTML.replace('Đơn vị tiền tệ USD','Đơn vị tiền tệ VND'),HTML.replace('Doanh thu bao gồm tất cả các lần phát hành','Doanh thu trong tuần'),HTML.replace('03/10/2023','03/10/2027'),HTML.replace('24.385','')]:self.assertFalse(x.legacy_cine(h,U,'2026-12-10'))
 def test_legacy_conflict(self):
  self.assertFalse(x.legacy_cine(HTML.replace('</table>','<tr><td>03/10/2023</td><td>9m</td><td>83 nghìn</td><td>10m</td><td>1</td><td>24.385</td></tr></table>'),U,'2026-12-10'))
 def test_identity(self):
  self.assertEqual(x.cine_candidate(HTML,U,G,[G],'2026-12-10')['approval'],'pending')
  self.assertIsNone(x.cine_candidate(HTML,U,{**G,'release_date_vn':'2023-09-23'},[{**G,'release_date_vn':'2023-09-23'}],'2026-12-10'))
  self.assertIsNone(x.cine_candidate(HTML,U,G,[G,{**G,'film_id':'other'}],'2026-12-10'))
 def test_real_title_spacing(self):
  film={**G,'title':'Live - #pháttrựctiếp','original_title':'Live - #pháttrựctiếp'}
  html=HTML.replace('Live (2023)','Live: Phát Trực Tiếp (2023)').replace('82,67 nghìn','82.67 nghìn - 71.71%').replace('03/10/2023','03/10/23').replace('24.385','24,385').replace('Nội địa</th>','Nội địa *</th>').replace('Tuần</th>','Tuần ***</th>').replace('Đơn vị tiền tệ USD','Đơn vị tiền tệ: USD')
  self.assertEqual(x.cine_candidate(html,U,film,[film],'2026-12-10')['value'],str(82670*24385))
 def test_queue(self):
  films=[F,G]; meta=[dict(film_id=G['film_id'],runtime_minutes='90',vn_release_type='3')]
  self.assertEqual(x.missing_queue(films,meta,set(),[],2013,2026,'2026-12-10')[0]['film_id'],G['film_id'])
  self.assertFalse(x.missing_queue(films,[],{F['film_id'],G['film_id']},[],2013,2026,'2026-12-10'))
 def test_existing_stop(self):
  self.assertTrue(x.recent_source_stop([{'source':'CINEMATONE_STOP_144','finished_at':'2026-12-10T06:00:00+00:00'}],NOW))
  self.assertEqual(x.url_key(U),x.url_key(U.replace('://','://www.')))
 def test_run_block_and_idempotence(self):
  db={'FILMS':[F,G]}; writes=[]
  def put(book,name,rows):
   writes.append(name);db.setdefault(name,[]).extend(rows)
  with patch.object(x,'read_rows',side_effect=lambda b,n:db.get(n,[])),patch.object(x,'upsert',side_effect=put):
   def stop(url):raise m.SourceStop('HTTP 403')
   r,s=x.run(None,2013,2026,fetch=stop,clock=NOW);self.assertEqual(len(r),1);self.assertEqual(s['blocked'],1)
   r,s=x.run(None,2013,2026,fetch=lambda u:self.fail('cooldown ignored'),clock=NOW);self.assertEqual(len(r),0);self.assertEqual(s['source_cooldown'],1)
   self.assertNotIn('BOX_OFFICE',writes);self.assertNotIn('BOX_OFFICE_LATEST',writes)
 def test_seed_only(self):
  with patch.object(x,'read_rows',side_effect=lambda b,n:[F] if n=='FILMS' else []),patch.object(x,'upsert'):
   r,s=x.run(None,2013,2026,limit=0,fetch=lambda u:self.fail('network call'),clock=NOW);self.assertEqual(len(r),1)
