import unittest, os
from copy import deepcopy
from datetime import datetime,timezone,timedelta,date
from types import SimpleNamespace
from unittest.mock import patch
from bs4 import BeautifulSoup
import calendar_expansion as c
import upcoming_intelligence as u
T=datetime(2026,12,11,9,tzinfo=timezone.utc);TODAY=T.astimezone(c.TZ).date();D='2027-02-06'
M='https://moveek.com/phim/phim-a/';C='https://cinematone.info/movies/Phim-A.htm';L='https://cinelink.vn/lich-chieu-phim/detail/phim-a'

def soup(s):return BeautifulSoup(s,'html.parser')
def obs(src='MOVEEK',url=M,**kw):return {**dict(source=src,source_url=url,title='Phim A',date=D,country=True,director='',kind='annual'),**kw}
def film(**kw):return {**dict(film_id='tmdb:42',title='Phim A',country='VN',status='Planned',source_url='https://www.themoviedb.org/movie/42',updated_at=T.isoformat(),release_date_vn='',director='Nguyễn A'),**kw}
def row(o,**kw):return {**dict(project_id=c.source_id(o),title=o['title'],film_id='',source_url=o['source_url'],planned_release_date=o['date'],stage='Lịch dự kiến',updated_at=T.isoformat(),verification_status='public_verified'),**kw}
class Calendar(unittest.TestCase):
 def setUp(self):
  self.p=patch.dict(os.environ,{k:'true' for k in c.FLAGS.values()});self.p.start();self.addCleanup(self.p.stop);self.db={}
 def read(self,b,s):return deepcopy(self.db.get(s,[]))
 def write(self,b,s,rr):
  k={'UPCOMING_PROJECTS':'project_id','REVIEW_QUEUE':'review_id'}[s];old={r[k]:r for r in self.db.get(s,[])}
  for r in rr:old.setdefault(r[k],{}).update({a:v for a,v in r.items() if v!=''})
  self.db[s]=list(old.values());return len(rr)
 def stage(self,*o,t=T):return c.stage(None,list(o),self.read,self.write,t)
 def visible(self):return u.visible_projects(self.read(None,'FILMS'),self.read(None,'UPCOMING_PROJECTS'),TODAY)
 def test_utf8_ignores_latin1_header(self):
  h='<h1>Phim Việt Nam 2027</h1>';r=SimpleNamespace(content=h.encode(),headers={'Content-Type':'text/html; charset=ISO-8859-1'},url=M)
  self.assertEqual(c.decode_html(r,'MOVEEK'),h)
 def test_invalid_encoding(self):
  with self.assertRaises(ValueError):c.decode_html(SimpleNamespace(content=b'\xff',headers={},url=M),'MOVEEK')
 def test_mojibake(self):
  h='<h1>Phim Viá»‡t Nam 2027</h1>'
  with self.assertRaises(ValueError):c.decode_html(SimpleNamespace(content=h.encode(),headers={},url=M),'MOVEEK')
 def test_moveek_annual(self):
  html='<h1>Phim Việt Nam 2027</h1><a href="/phim/phim-a/"><b>06/02</b> Phim A</a><aside><a href="/phim/sidebar/">01/01 Sidebar</a></aside><a href="https://evil.test/phim/x/">01/01 Foreign</a><a href="/phim/wrong/">29/02 Sai</a>'
  out=c.moveek_annual(soup(html),'https://moveek.com/phim-viet-nam-2027/',2027);self.assertEqual(len(out),1);self.assertEqual(out[0]['date'],D);self.assertEqual(out[0]['title'],'Phim A')
 def test_wrong_annual(self):self.assertEqual(c.moveek_annual(soup('<h1>Phim Việt Nam 2026</h1><a href="/phim/a/">06/02 A</a>'),M,2027),[])
 def test_moveek_duplicate_disagree(self):self.assertEqual(c.moveek_annual(soup('<h1>Phim Việt Nam 2027</h1><a href="/phim/a/">06/02 Phim A</a><a href="/phim/a/">07/02 Phim A</a>'),M,2027),[])
 def test_cine_list(self):
  h='<h1>Lịch phát hành phim chiếu rạp</h1><a href="/movies/Phim-A.htm">Phim Việt</a><a href="/movies/Phim-A.htm">Phim A</a><a href="/movies/US.htm">Foreign</a>'
  self.assertEqual(c.list_cinema('CINEMATONE',soup(h),c.PAGES['CINEMATONE']),[dict(url=C,title='Phim A',date='')])
 def test_cine_detail(self):
  h='<h1>Phim A (2027)</h1><a href="/movies/nations/vietnam/">Việt Nam</a><p>Phát hành tại Việt Nam</p><p>06 Tháng 02, 2027</p>'
  o=c.parse_detail('CINEMATONE',soup(h),C,dict(title='Phim A'));self.assertTrue(o['country']);self.assertEqual(o['date'],D)
  self.assertIsNone(c.parse_detail('CINEMATONE',soup(h.replace('Việt Nam</a>','Mỹ</a>')),C,dict(title='Phim A')))
 def test_cine_unsafe_country_url(self):
  h='<h1>Phim A</h1><a href="https://evil.test/movies/nations/vietnam/">Việt Nam</a><p>Ngày khởi chiếu: 06/02/2027</p>'
  self.assertIsNone(c.parse_detail('CINEMATONE',soup(h),C,dict(title='Phim A')))
 def test_cinelink_card(self):
  h='<h1>Phim chiếu rạp</h1><a href="/lich-chieu-phim/detail/phim-a"><span>SẮP CHIẾU</span><h3>Phim A</h3><p>Khởi chiếu 06.02.2027</p></a><a href="/lich-chieu-phim/detail/past">ĐANG CHIẾU Chiếu từ 01.12.2026</a>'
  self.assertEqual(c.list_cinema('CINELINK',soup(h),c.PAGES['CINELINK']),[dict(url=L,title='Phim A',date=D)])
 def test_cinelink_conflicting_detail_dates(self):
  h='<h1>Phim A</h1><p>Khởi chiếu: 06/02/2027 - 19:00</p><p>Ngày khởi chiếu: 07/02/2027</p>'
  self.assertIsNone(c.parse_detail('CINELINK',soup(h),L,dict(title='Phim A',date=D)))
 def test_cinelink_list_detail_mismatch(self):
  h='<h1>Phim A</h1><p>Khởi chiếu: 06/02/2027</p>'
  self.assertIsNone(c.parse_detail('CINELINK',soup(h),L,dict(title='Phim A',date='2027-02-07')))
 def test_cinelink_director(self):
  h='<h1>Phim A</h1><p>Khởi chiếu: 06/02/2027 - 19:00</p><p>Ngày khởi chiếu: 6/2/2027</p><p>Đạo diễn: Nguyễn A</p>'
  o=c.parse_detail('CINELINK',soup(h),L,dict(title='Phim A',date=D));self.assertFalse(o['country']);self.assertEqual(o['director'],'Nguyễn A')
 def test_one_source_no_film_created(self):
  self.assertEqual(self.stage(obs()),1);self.assertEqual(len(self.visible()),1);self.assertNotIn('FILMS',self.db);self.assertEqual(self.stage(obs()),0)
 def test_cinelink_unknown_country_private(self):
  self.stage(obs('CINELINK',L,country=False));self.assertEqual(self.db['UPCOMING_PROJECTS'][0]['verification_status'],'candidate');self.assertEqual(self.visible(),[])
 def test_country_corroboration(self):
  self.stage(obs());self.stage(obs('CINELINK',L,country=False));self.assertEqual(len(self.visible()),1);self.assertTrue(all(x['verification_status']=='public_verified' for x in self.db['UPCOMING_PROJECTS']))
 def test_existing_undated_overlay(self):
  self.db['FILMS']=[film()];self.stage(obs());p=self.visible();self.assertEqual(len(p),1);self.assertEqual(p[0]['planned_release_date'],D);self.assertIn('Moveek',p[0]['stage']);self.assertEqual(self.db['FILMS'][0]['release_date_vn'],'')
 def test_existing_date_preserved(self):
  self.db['FILMS']=[film(release_date_vn='2027-02-07')];self.stage(obs());self.assertEqual(self.visible()[0]['planned_release_date'],'2027-02-07');self.assertEqual(len(self.db['REVIEW_QUEUE']),1)
 def test_cinelink_exact_director(self):
  self.db['FILMS']=[film()];self.stage(obs('CINELINK',L,country=False,director='Nguyen A'));self.assertEqual(self.visible()[0]['planned_release_date'],D)
 def test_ambiguous_films(self):
  self.db['FILMS']=[film(),film(film_id='tmdb:43')];self.assertEqual(self.stage(obs()),0)
 def test_foreign_and_released(self):
  for f in (film(country='US'),film(status='Released')):
   self.db={'FILMS':[f]};self.assertEqual(self.stage(obs()),0)
 def test_conflicting_sources(self):
  self.stage(obs(),obs('CINEMATONE',C,date='2027-02-07'));self.assertEqual(self.visible(),[]);self.assertEqual(len(self.db['REVIEW_QUEUE']),2)
 def test_same_source_changed(self):
  self.stage(obs());self.stage(obs(date='2027-02-07'));self.assertEqual(self.db['UPCOMING_PROJECTS'][0]['verification_status'],'review');self.assertEqual(self.visible(),[]);self.stage(obs());self.assertEqual(self.visible(),[])
 def test_list_detail_disagree(self):
  self.stage(obs(),obs(kind='detail',date='2027-02-07'));self.assertEqual(self.visible(),[]);self.assertEqual(self.db['UPCOMING_PROJECTS'][0]['verification_status'],'review')
 def test_rejected(self):
  self.db['UPCOMING_PROJECTS']=[row(obs(),verification_status='rejected')];self.assertEqual(self.stage(obs()),0);self.assertEqual(self.visible(),[])
 def test_source_disabled(self):
  self.stage(obs());os.environ['MOVEEK_ALLOWED']='false';self.assertEqual(self.visible(),[])
 def test_old_observation(self):
  self.db['UPCOMING_PROJECTS']=[row(obs(),updated_at=(T-timedelta(days=15)).isoformat())];self.assertEqual(self.visible(),[])
 def test_manual_date_preserved(self):
  self.db['UPCOMING_PROJECTS']=[dict(project_id='manual:1',title='Phim A',planned_release_date='2027-02-08',source_url='https://example.org/movie',verification_status='public_verified')];self.stage(obs());self.assertEqual(self.visible()[0]['planned_release_date'],'2027-02-08');self.assertEqual(len(self.db['REVIEW_QUEUE']),1)
 def test_alias_date_conflict(self):
  self.db['FILMS']=[film(original_title='Film A')];self.stage(obs(),obs('CINEMATONE',C,title='Film A',date='2027-02-07'));self.assertEqual(len(self.visible()),1);self.assertEqual(self.visible()[0]['planned_release_date'],'')
 def test_director_conflict(self):
  self.db['FILMS']=[film()];self.stage(obs(director='Other'));self.assertEqual(self.visible()[0]['planned_release_date'],'');self.assertEqual(len(self.db['REVIEW_QUEUE']),1)
 def test_outside_horizon(self):self.assertEqual(self.stage(obs(date='2030-01-01'),obs(date='2026-12-01')),0)
if __name__=='__main__':unittest.main()
