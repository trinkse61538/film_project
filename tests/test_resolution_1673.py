import unittest,os
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from unittest.mock import patch
from bs4 import BeautifulSoup
import calendar_expansion as c
import discovery_resolution as d
T=datetime(2026,12,11,9,tzinfo=timezone.utc);D='2027-01-15';A='https://moveek.com/phim/a/';L='https://cinelink.vn/lich-chieu-phim/detail/a';C='https://cinematone.info/movies/A.htm';BASE='https://moveek.com/phim-viet-nam-2027/'
def soup(s):return BeautifulSoup(s,'html.parser')
def claim(src,url,**kw):return {**dict(source=src,source_url=url,title='Phim A',date=D,country=True,director='',kind='annual'),**kw}
def row(src,url,**kw):return {**dict(project_id=c.source_id(claim(src,url)),title='Phim A',film_id='',director='',source_url=url,planned_release_date=D,updated_at=T.isoformat(),verification_status='public_verified'),**kw}
def annual(x):return c.moveek_annual(soup('<h1>Phim Việt Nam 2027</h1>'+x),BASE,2027)
class Resolution(unittest.TestCase):
 def setUp(self):
  self.p=patch.dict(os.environ,{k:'true' for k in c.FLAGS.values()});self.p.start();self.addCleanup(self.p.stop);self.db={}
 def read(self,b,s):return deepcopy(self.db.get(s,[]))
 def write(self,b,s,rr):
  k={'UPCOMING_PROJECTS':'project_id','REVIEW_QUEUE':'review_id'}[s];old={r[k]:r for r in self.db.get(s,[])}
  for r in rr:old.setdefault(r[k],{}).update(r)
  self.db[s]=list(old.values())
 def rec(self):return d.reconcile(None,self.read,self.write,T)
 def test_ref(self):self.assertEqual(d.moveek_clean(A+'?ref=country-1'),A)
 def test_ref_exact(self):
  for q in ('?ref=country-1&x=1','?ref=country-0','?period=day','?ref=country-1#x','?ref=country-1&ref=country-2'):
   self.assertFalse(d.moveek_clean(A+q))
 def test_ref_foreign(self):self.assertFalse(d.moveek_clean('https://other.com/phim/a/?ref=country-1'))
 def test_ref_card_prefix(self):self.assertEqual(annual('<a href="/phim/a/?ref=country-1"><span>15/01</span><h3>Phim A</h3></a>')[0]['source_url'],A)
 def test_ref_card_suffix(self):self.assertEqual(annual('<a href="/phim/a/?ref=country-1"><h3>Phim A</h3>15/01</a>')[0]['title'],'Phim A')
 def test_ref_sibling_date(self):self.assertEqual(annual('<div><h3><a href="/phim/a/?ref=country-1">Phim A</a></h3><span>15/01</span></div>')[0]['date'],D)
 def test_two_titles_no_borrow(self):self.assertEqual(annual('<div><a href="/phim/a/?ref=country-1">Phim A</a><a href="/phim/b/?ref=country-2">Phim B</a>15/01</div>'),[])
 def test_two_dates_no_borrow(self):self.assertEqual(annual('<div><a href="/phim/a/?ref=country-1">Phim A</a>15/01 16/01</div>'),[])
 def test_ref_dedupe(self):self.assertEqual(len(annual('<a href="/phim/a/?ref=country-1">15/01 Phim A</a><a href="/phim/a/">15/01 Phim A</a>')),1)
 def test_ref_disagreement(self):self.assertEqual(annual('<a href="/phim/a/?ref=country-1">15/01 Phim A</a><a href="/phim/a/">16/01 Phim A</a>'),[])
 def test_ref_wrong_year(self):self.assertEqual(annual('<a href="/phim/a/?ref=country-1">15/01/2028 Phim A</a>'),[])
 def test_cine_future_label(self):
  h='<h1>Phim A (2027)</h1><a href="/movies/nations/vietnam.htm">Việt Nam</a><p>Dự kiến phát hành tại Việt Nam</p><p>15 Tháng 01, 2027</p>'
  self.assertEqual(c.parse_detail('CINEMATONE',soup(h),C,{'title':'Phim A'})['date'],D)
 def test_cine_inline_label(self):
  h='<h1>Phim A (2027)</h1><a href="/movies/nations/vietnam.htm">Việt Nam</a><p>Dự kiến phát hành tại Việt Nam: 15 Tháng 01, 2027</p>'
  self.assertEqual(c.parse_detail('CINEMATONE',soup(h),C,{'title':'Phim A'})['date'],D)
 def test_cine_world_not_vn(self):
  h='<h1>Phim A (2027)</h1><a href="/movies/nations/vietnam.htm">Việt Nam</a><p>Dự kiến phát hành</p><p>15 Tháng 01, 2027</p>'
  self.assertIsNone(c.parse_detail('CINEMATONE',soup(h),C,{'title':'Phim A'}))
 def test_persisted_candidate(self):
  self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A)]
  self.assertEqual(self.rec(),1);self.assertEqual(self.rec(),0);self.assertEqual(self.db['UPCOMING_PROJECTS'][0]['updated_at'],T.isoformat())
 def test_source_pipeline_with_persisted_candidate(self):
  import upcoming_intelligence as u
  self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate')]
  claims=annual('<a href="/phim/a/?ref=country-1">15/01 Phim A</a>')
  self.assertEqual(c.stage(None,claims,self.read,self.write,T),1)
  self.assertEqual(self.rec(),1)
  self.assertEqual(len(u.visible_projects([],self.db['UPCOMING_PROJECTS'],T.astimezone(c.TZ).date())),1)
  self.assertNotIn('FILMS',self.db)
 def test_candidate_without_proof(self):self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate')];self.assertEqual(self.rec(),0)
 def test_conflicting_dates(self):self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A),row('CINEMATONE',C,planned_release_date='2027-01-16')];self.assertEqual(self.rec(),0)
 def test_rejected_blocks(self):self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A),row('CINEMATONE',C,verification_status='rejected')];self.assertEqual(self.rec(),0)
 def test_expired_evidence(self):self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A,updated_at=(T-timedelta(days=15)).isoformat())];self.assertEqual(self.rec(),0)
 def test_disabled_evidence(self):self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A)];os.environ['MOVEEK_ALLOWED']='false';self.assertEqual(self.rec(),0)
 def test_director_conflict(self):self.db['UPCOMING_PROJECTS']=[row('CINELINK',L,verification_status='candidate',director='A'),row('MOVEEK',A,director='B')];self.assertEqual(self.rec(),0)
 def test_existing_foreign(self):self.db={'UPCOMING_PROJECTS':[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A)],'FILMS':[dict(film_id='tmdb:1',title='Phim A',country='US')]};self.assertEqual(self.rec(),0)
 def test_existing_date_conflict(self):self.db={'UPCOMING_PROJECTS':[row('CINELINK',L,verification_status='candidate'),row('MOVEEK',A)],'FILMS':[dict(film_id='tmdb:1',title='Phim A',country='VN',release_date_vn='2027-01-16')]};self.assertEqual(self.rec(),0)
 def test_press_candidate(self):
  h='<h1>Điện ảnh Việt công bố dự án</h1><article><p>Dự án phim <i>Ngày Mới</i> đang hậu kỳ.</p></article>'
  r=d.press_candidates(soup(h),d.PRESS_SEEDS[0],T);self.assertEqual(len(r),1);self.assertEqual(r[0]['title'],'Ngày Mới');self.assertEqual(r[0]['verification_status'],'candidate');self.assertNotIn('planned_release_date',r[0])
 def test_press_multi_title(self):self.assertEqual(d.press_candidates(soup('<h1>Điện ảnh Việt</h1><article><p>Phim <i>Aaa</i> và <i>Bbb</i> khai máy</p></article>'),d.PRESS_SEEDS[0],T),[])
 def test_press_tv(self):self.assertEqual(d.press_candidates(soup('<h1>Phim truyền hình VTV</h1><article><p>Phim điện ảnh <i>Ngày Mới</i> khai máy</p></article>'),d.PRESS_SEEDS[0],T),[])
 def test_press_foreign_url(self):self.assertFalse(d.press_url('https://evil.test/abc-12345678901.htm'))
 def test_press_link_selection(self):
  p='<a href="/du-an-phim-100261111153441491.htm">Phim Việt công bố dự án</a><a href="/other-12345678901.htm">Tin thể thao</a>'
  self.assertEqual(len(d.press_links(soup(p))),1)
 def test_press_opt_out(self):
  with patch.dict(os.environ,{d.PRESS_FLAG:'false'}):self.assertEqual(d.run_press(None),0)
if __name__=='__main__':unittest.main()
