import os, unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch
import revenue_recovery as r
import film_discovery as d
import multi_revenue as m
from schema import SCHEMA
from test_film_discovery import M,G,MOVE,GAL,DAY,tmdb_record

CLOCK=datetime(2026,12,9,tzinfo=timezone.utc)
F=dict(film_id='tmdb:1075228',title='Con Nhót Mót Chồng',release_year='2023',release_date_vn='2023-04-28',country='VN',director='Vũ Ngọc Đãng')
E=dict(evidence_id='ev1',title='Chuyện Xóm Tui: Con Nhót Mót Chồng',release_year='2023',release_date_vn='2023-04-28',source='CINEMATONE',source_url='https://cinematone.info/movies/profit/Test.htm',as_of='2023-06-01',revenue_vnd='76231150000',scope='VN',revenue_period='total',status='review',currency='USD')
B=dict(film_id='tmdb:12',title='Bố Già',release_year='2021',release_date_vn='2021-03-12',country='VN',director='Trấn Thành; Vũ Ngọc Đãng')
RANK='<h1>Bảng xếp hạng doanh thu phòng vé Việt Nam</h1><div><span>#7</span><span>2021</span><h3>Bố Già</h3><p>ĐD: Trấn Thành</p><strong>427 tỷ đồng</strong><a href="/phim/bo-gia">Chi tiết →</a></div>'
DETAIL='<h1>Doanh thu phim Bố Già</h1><p>Theo số liệu công bố gần nhất (Kết thúc chiếu tại VN, 10/04/2021), Bố Già đạt 427 tỷ đồng, theo Thanh Niên.</p>'
class RecoveryTests(unittest.TestCase):
 def test_exact_alias_date(self):
  self.assertEqual(r.matching(E,[F])[0],F)
  self.assertIsNone(r.matching({**E,'release_date_vn':'2023-04-29'},[F])[0])
 def test_no_sequel_false_match(self):
  f={**F,'title':'Làm Giàu Với Ma 2: Cuộc Chiến Hột Xoàn','release_year':'2025','release_date_vn':'2025-08-29'}
  self.assertIsNone(r.matching({**E,'title':'Làm Giàu Với Ma','release_year':'2025','release_date_vn':'2025-08-29'},[f])[0])
 def test_foreign_and_duplicate(self):
  self.assertIsNone(r.matching(E,[{**F,'country':'US'}])[0]);self.assertIsNone(r.matching(E,[F,{**F,'film_id':'other'}])[0])
 def test_director_conflict(self):self.assertIsNone(r.matching({**E,'director':'Other'},[F])[0])
 def test_dates_need_independent_director(self):
  e={**E,'release_date_vn':'2023-05-05'};p=dict(title=F['title'],release_year='2023',director=F['director'],source='DOANHTHUPHIM')
  self.assertEqual(r.matching(e,[F],[p])[0],F)
  self.assertIsNone(r.matching(e,[F],[{**p,'source':'CINEMATONE'}])[0]);self.assertIsNone(r.matching({**e,'release_date_vn':'2023-05-20'},[F],[p])[0])
 def test_rank_link_and_no_fake_date(self):
  rows=r.parse_rankings(RANK);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['source_url'],r.DTP_SEEDS['Bố Già']);self.assertFalse(rows[0]['as_of'])
  self.assertEqual(rows[0]['revenue_vnd'],'427000000000');self.assertEqual(r.parse_rankings('<a href="https://evil.example/phim/bo-gia">X</a>'),[])
 def test_dated_detail(self):
  h=r.parse_rankings(RANK)[0];row=r.dtp_detail(DETAIL,h['source_url'],h)[0];self.assertEqual(row['as_of'],'2021-04-10');self.assertEqual(row['revenue_vnd'],'427000000000')
  self.assertEqual(r.dtp_detail(DETAIL.replace('tại VN','toàn cầu'),h['source_url'],h),[]);self.assertEqual(r.dtp_detail(DETAIL.replace('427 tỷ','hơn 427 tỷ'),h['source_url'],h),[]);self.assertEqual(r.dtp_detail(DETAIL.replace('10/04/2021','10/04/2030'),h['source_url'],h),[])
 def test_bov_attribution_nested(self):
  h=r.parse_rankings(RANK)[0];detail=DETAIL.replace('Kết thúc chiếu tại VN, 10/04/2021','Tổng kết rời rạp (10/04), 10/04/2021').replace('Thanh Niên','Thanh Niên dẫn số liệu Box Office Vietnam')
  self.assertEqual(len(r.dtp_detail(detail,h['source_url'],h)),1);self.assertEqual(r.dtp_detail(detail.replace(' dẫn số liệu Box Office Vietnam',''),h['source_url'],h),[])
 def test_mojo_annual_review_only(self):
  f={**F,'title':'Con Nhót Mót Chồng','original_title':'The Film'};url=r.mojo_annual_url(2023)
  html='<h1>Vietnamese Box Office For 2023</h1><table><tr><th>Rank</th><th>Release</th><th>Gross</th><th>Total Gross</th></tr><tr><td>1</td><td>The Film</td><td>$1,200,000</td><td>$2,000,000</td></tr></table>'
  rows=r.parse_mojo(html,url,2023,[f],'now');self.assertEqual(len(rows),1);self.assertEqual(rows[0]['original_value'],'$1,200,000');self.assertEqual(rows[0]['revenue_period'],'calendar_year');self.assertEqual(rows[0]['revenue_vnd'],'');self.assertEqual(m.publish_candidates(rows,[f],[]),[])
  self.assertEqual(r.parse_mojo(html.replace('Vietnamese','Japanese'),url,2023,[f],'now'),[]);self.assertFalse(m.valid_url('MOJO',url+'&other=1'));self.assertTrue(m.valid_url('MOJO',url))
 def test_moveek_alternative_layout(self):
  html='<h1>Lịch phim Việt Nam 2026</h1><div><span>18/09</span><a href="/phim/bong-ma-nha-hat/">Bóng Ma Nhà Hát</a></div>'
  self.assertEqual(d.list_links('MOVEEK',html,d.MOVE,2026),{M:'Bóng Ma Nhà Hát'})
 def test_reverse_search(self):
  e={**E,'title':'Bóng Ma Nhà Hát','release_year':'2026','release_date_vn':DAY}
  def fetch(path,**kw):return {'results':[{'id':42,'title':e['title']}]} if path=='search/movie' else tmdb_record()
  self.assertEqual(r.reverse_lookup(e,{},[],fetch)['id'],42)
  self.assertIsNone(r.reverse_lookup({**e,'release_date_vn':'2026-09-01'},{},[],fetch))

class FlowTests(unittest.TestCase):
 def setUp(self):
  self.data={'FILMS':[deepcopy(F)],'REVENUE_EVIDENCE':[deepcopy(E)]};self.calls=[]
  self.env=patch.dict(os.environ,{'MOJO_ALLOWED':'false','CINEMATONE_ALLOWED':'true','DOANHTHUPHIM_ALLOWED':'false','PRESS_REVENUE_ALLOWED':'false','DANTRI_REVENUE_ALLOWED':'false','TIENPHONG_REVENUE_ALLOWED':'false','BOV_ALLOWED':'false','TMDB_ALLOWED':'false','MOVEEK_ALLOWED':'false','GALAXY_DISCOVERY_ALLOWED':'false'});self.env.start();self.addCleanup(self.env.stop)
  def read(b,t):return deepcopy(self.data.get(t,[]))
  def up(b,t,rows):
   k=SCHEMA[t][0];old={a[k]:a for a in self.data.get(t,[])}
   for x in rows:old.setdefault(x[k],{}).update({a:v for a,v in x.items() if v!=''})
   self.data[t]=list(old.values());return len(rows)
  for mod in ('revenue_recovery','coverage'):
   for fn,impl in [('read_rows',read),('upsert',up)]:
    a=patch(mod+'.'+fn,impl);a.start();self.addCleanup(a.stop)
 def test_recovery_idempotent(self):
  self.assertEqual(r.run(None,2023,2023,clock=CLOCK),1);self.assertEqual(r.run(None,2023,2023,clock=CLOCK),0);self.assertEqual(len(self.data['BOX_OFFICE']),1);self.assertEqual(self.data['REVENUE_EVIDENCE'][0]['status'],'verified')
 def test_disabled_and_rejected(self):
  os.environ['CINEMATONE_ALLOWED']='false';self.assertEqual(r.run(None,2023,2023,clock=CLOCK),0);os.environ['CINEMATONE_ALLOWED']='true';self.data['REVENUE_EVIDENCE'][0]['status']='rejected';self.assertEqual(r.run(None,2023,2023,clock=CLOCK),0)
 def test_dtp_import(self):
  os.environ['DOANHTHUPHIM_ALLOWED']='true';self.data={'FILMS':[B]}
  def fetch(u):return RANK if u==m.DTP else DETAIL
  self.assertEqual(r.run(None,2021,2021,clock=CLOCK,fetchers={'DOANHTHUPHIM':fetch}),1);self.assertEqual(self.data['BOX_OFFICE'][0]['revenue_vnd'],'427000000000');self.assertEqual(r.run(None,2021,2021,clock=CLOCK,fetchers={'DOANHTHUPHIM':fetch}),0)
 def test_blocked_source_stops(self):
  os.environ['DOANHTHUPHIM_ALLOWED']='true';self.data={'FILMS':[B]}
  def blocked(u):self.calls.append(u);raise m.SourceStop('HTTP 403')
  self.assertEqual(r.run(None,2021,2021,clock=CLOCK,fetchers={'DOANHTHUPHIM':blocked}),0);self.assertEqual(self.calls,[m.DTP])
 def test_local_two_sources(self):
  os.environ.update(MOVEEK_ALLOWED='true',GALAXY_DISCOVERY_ALLOWED='true',CINEMATONE_ALLOWED='true');self.data={'FILMS':[],'REVENUE_EVIDENCE':[{**E,'title':'Bóng Ma Nhà Hát','release_year':'2026','release_date_vn':DAY,'as_of':'2026-11-01'}]}
  def cine(u):return '<h1>Not verified</h1>'
  fetchers={'MOVEEK':lambda u:MOVE,'GALAXY':lambda u:GAL,'CINEMATONE':cine}
  self.assertEqual(r.run(None,2026,2026,clock=CLOCK,fetchers=fetchers),1);self.assertEqual(len(self.data['FILMS']),1);self.assertTrue(self.data['FILMS'][0]['film_id'].startswith('filmos:'));self.assertEqual(r.run(None,2026,2026,clock=CLOCK,fetchers=fetchers),0)
 def test_reopen_only_matching_identity(self):
  os.environ['BOV_ALLOWED']='true';self.data['REVENUE_EVIDENCE']=[];u='https://v1.boxofficevietnam.com/movie/con-nhot-mot-chong/'
  self.data['BOX_OFFICE_QUEUE']=[dict(queue_id='a',source_url=u,status='review',last_error='identity_unmatched',next_due='2026-12-20T00:00:00+00:00'),dict(queue_id='b',source_url='https://v1.boxofficevietnam.com/movie/x/',status='review',last_error='public_page_not_found',next_due='2026-12-20T00:00:00+00:00')]
  r.run(None,2023,2023,clock=CLOCK);self.assertEqual(self.data['BOX_OFFICE_QUEUE'][0]['next_due'],CLOCK.isoformat());self.assertEqual(self.data['BOX_OFFICE_QUEUE'][1]['next_due'],'2026-12-20T00:00:00+00:00')
if __name__=='__main__':unittest.main()
