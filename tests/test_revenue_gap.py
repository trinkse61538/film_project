import unittest,os
from unittest.mock import patch
from datetime import datetime, timezone
from copy import deepcopy
import revenue_gap as g
import revenue_recovery as r
import multi_revenue as m
from enrich import key
from schema import SCHEMA

# Reduced structural fixtures of public extracted HTML, retrieved 2026-12-09.
# https://doanhthuphim.vn/tong-hop and /phim/bo-gia, /phim/tiec-trang-mau.
# These are not raw runner response bytes or an assertion of audited gross.
URL='https://doanhthuphim.vn/phim/bo-gia'
TIEC='https://doanhthuphim.vn/phim/tiec-trang-mau'
DIR='''<h1>Bảng xếp hạng doanh thu mọi thời đại</h1><p>Phim quốc tế chiếu tại Việt Nam</p><section><p>#72021</p><p>Bố Già</p><p>ĐD: Trấn Thành</p><p>427 tỷ đồng<a href="/phim/bo-gia">Chi tiết →</a></p><p>#282020</p><p>Tiệc Trăng Máu</p><p>ĐD: Nguyễn Quang Dũng</p><p>175 tỷ đồng<a href="/phim/tiec-trang-mau">Chi tiết →</a></p></section>'''
BO='''<h1>Doanh thu phim Bố Già</h1>2021<p>Đạo diễn: Trấn Thành, Vũ Ngọc Đãng · Khởi chiếu: 05/03/2021 · Hài</p><h2>Các mốc doanh thu đã công bố</h2><p>Theo số liệu công bố gần nhất (Kết thúc chiếu tại VN, 10/04/2021), Bố Già đạt 427 tỷ đồng, theo Thanh Niên.</p>'''
TT='''<h1>Doanh thu phim Tiệc Trăng Máu</h1>2020<p>Đạo diễn: Nguyễn Quang Dũng · Khởi chiếu: 23/10/2020 · Hài</p><h2>Các mốc doanh thu đã công bố</h2><p>Theo số liệu công bố gần nhất (Tổng kết phòng vé, 30/11/2020), Tiệc Trăng Máu đạt 175 tỷ đồng, theo VnExpress.</p>'''
B=dict(film_id='tmdb:12',title='Bố Già',release_year='2021',release_date_vn='2021-03-12',country='VN',director='Trấn Thành; Vũ Ngọc Đãng')
T=dict(film_id='tmdb:13',title='Tiệc Trăng Máu',release_year='2020',release_date_vn='2020-10-23',country='VN',director='Nguyễn Quang Dũng')
STAMP='2026-12-09T00:00:00+00:00'

class GapTests(unittest.TestCase):
 def test_glued_rank_and_links(self):
  links,rows=g.directory(DIR);self.assertEqual(len(rows),2);self.assertEqual(links[URL]['release_year'],'2021');self.assertTrue(links[TIEC]['vn_ranking'])
 def test_detail_without_rank(self):
  rows,reason=g.detail(BO,URL);self.assertEqual(reason,'dated_domestic');self.assertEqual(rows[0]['release_year'],'2021');self.assertEqual(rows[0]['release_date_vn'],'2021-03-05');self.assertEqual(rows[0]['revenue_vnd'],'427000000000');self.assertEqual(r.matching(rows[0],[B])[0],B)
 def test_scope_unknown_without_chart(self):
  rows,reason=g.detail(TT,TIEC);self.assertEqual(reason,'scope_unconfirmed');self.assertEqual(rows[0]['scope'],'unknown');self.assertEqual(rows[0]['status'],'review')
 def test_chart_context(self):
  links,_=g.directory(DIR);rows,reason=g.detail(TT,TIEC,links[TIEC]);self.assertEqual(reason,'dated_domestic');self.assertEqual(rows[0]['scope'],'VN');self.assertEqual(r.matching(rows[0],[T])[0],T)
  rows,reason=g.detail(TT,TIEC,{**links[TIEC],'revenue_vnd':'180000000000'});self.assertEqual(reason,'scope_unconfirmed')
 def test_worldwide_blocked_even_with_chart(self):
  links,_=g.directory(DIR);self.assertEqual(g.detail(TT.replace('Tổng kết phòng vé','Tổng kết phòng vé toàn cầu'),TIEC,links[TIEC])[0],[])
 def test_lower_bound_review_only(self):
  rows,_=g.detail(BO.replace('427 tỷ','hơn 427 tỷ'),URL);self.assertEqual(rows[0]['revenue_period'],'review_total');self.assertEqual(rows[0]['status'],'review')
 def test_date_validation(self):
  self.assertEqual(g.detail(BO.replace('10/04/2021','10/04/2099'),URL)[0],[]);self.assertEqual(g.detail(BO.replace('10/04/2021','10/04/2020'),URL)[0],[])
 def test_wrong_title_and_foreign(self):
  self.assertEqual(g.detail(BO,TIEC)[0],[]);rows,_=g.detail(BO,URL);self.assertIsNone(r.matching(rows[0],[{**B,'country':'US'}])[0]);self.assertIsNone(r.matching(rows[0],[B,{**B,'film_id':'other'}])[0])
 def test_priority_without_metadata(self):
  links={URL:{},TIEC:{},'https://doanhthuphim.vn/phim/unknown':{}};jobs,stats=g.select(links,[B,T],{T['film_id']},{},2018,2023,STAMP,1);self.assertEqual(jobs[0][3],URL);self.assertEqual(stats['known'],1)
 def test_retry_and_range(self):
  links={URL:{},TIEC:{}};state={'recovery-dtp:'+key(URL):{'next_due':'2026-12-20','result':'HTTP 403'},'gap-dtp:'+key(TIEC):{'offset':'2020','next_due':STAMP}};jobs,stats=g.select(links,[],set(),state,2024,2026,STAMP,25);self.assertFalse(jobs);self.assertEqual(stats['cooldown'],1);self.assertEqual(stats['outside'],1)
 def test_known_parser_miss_reopened(self):
  jobs,_=g.select({URL:{}},[B],set(),{'recovery-dtp:'+key(URL):{'next_due':'2026-12-20','result':'no_explicit_dated_vn_total'}},2018,2023,STAMP,25);self.assertEqual(len(jobs),1)
 def test_non_source_links(self):
  self.assertFalse(g.valid_detail('https://evil.example/phim/bo-gia'));self.assertFalse(g.valid_detail(URL+'?x=1'));self.assertFalse(g.valid_detail('https://doanhthuphim.vn/phim/bo-gia/login'))

class GapFlow(unittest.TestCase):
 def setUp(self):
  self.data={'FILMS':[B,T]};self.calls=[]
  self.env=patch.dict(os.environ,{'DOANHTHUPHIM_ALLOWED':'true','CINEMATONE_ALLOWED':'false','PRESS_REVENUE_ALLOWED':'false','DANTRI_REVENUE_ALLOWED':'false','TIENPHONG_REVENUE_ALLOWED':'false','BOV_ALLOWED':'false','TMDB_ALLOWED':'false','MOVEEK_ALLOWED':'false','GALAXY_DISCOVERY_ALLOWED':'false','MOJO_ALLOWED':'false'});self.env.start();self.addCleanup(self.env.stop)
  def read(b,t):return deepcopy(self.data.get(t,[]))
  def up(b,t,rows):
   k=SCHEMA[t][0];old={a[k]:a for a in self.data.get(t,[])}
   for x in rows:old.setdefault(x[k],{}).update({a:v for a,v in x.items() if v!=''})
   self.data[t]=list(old.values());return len(rows)
  for mod in (r,m):
   for fn,impl in [('read_rows',read),('upsert',up)]:
    q=patch.object(mod,fn,impl);q.start();self.addCleanup(q.stop)
 def run_gap(self,fetch,limit=2):return r.run(None,2018,2023,clock=datetime.fromisoformat(STAMP),fetchers={'DOANHTHUPHIM':fetch},limit=limit)
 def test_source_layout_flow_idempotent(self):
  def fetch(u):return {m.DTP:DIR,URL:BO,TIEC:TT}.get(u,'<h1>No profile</h1>')
  self.assertEqual(self.run_gap(fetch),2);self.assertEqual(len(self.data['BOX_OFFICE']),2);self.assertEqual(self.run_gap(fetch),0)
 def test_unknown_rank_detail_fetched(self):
  def fetch(u):
   self.calls.append(u);return '<a href="/phim/bo-gia">Chi tiết</a>' if u==m.DTP else BO if u==URL else '<h1>No profile</h1>'
  self.assertEqual(self.run_gap(fetch,1),1);self.assertIn(URL,self.calls)
 def test_stop_at_first_block_and_persist(self):
  def fetch(u):
   self.calls.append(u)
   if u==m.DTP:return DIR
   raise m.SourceStop('HTTP 403')
  self.assertEqual(self.run_gap(fetch),0);self.assertEqual(len(self.calls),2);self.assertEqual(self.run_gap(fetch),0);self.assertEqual(len(self.calls),2)
 def test_review_scope_stays_review_on_multi_reconcile(self):
  ev={**g.detail(TT,TIEC)[0][0],'evidence_id':'test','film_id':T['film_id']};self.data['REVENUE_EVIDENCE']=[ev]
  self.assertEqual(m.run(None,2018,2023,'reconcile'),0);self.assertEqual(self.data['REVENUE_EVIDENCE'][0]['scope'],'unknown');self.assertEqual(self.data['REVENUE_EVIDENCE'][0]['status'],'review')
 def test_existing_revenue_not_overwritten(self):
  self.data['BOX_OFFICE']=[dict(snapshot_id='old',film_id=B['film_id'],as_of='2021-04-10',revenue_vnd='395000000000',scope='VN',revenue_period='total',source_url=URL,captured_at=STAMP)]
  def fetch(u):return {m.DTP:DIR,URL:BO,TIEC:TT}.get(u,'<h1>No profile</h1>')
  self.assertEqual(self.run_gap(fetch,1),1);self.assertEqual(next(x for x in self.data['BOX_OFFICE'] if x['film_id']==B['film_id'])['revenue_vnd'],'395000000000')

if __name__=='__main__':unittest.main()
