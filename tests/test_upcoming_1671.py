import unittest
from datetime import date,datetime,timezone,timedelta
from copy import deepcopy
from bs4 import BeautifulSoup
import upcoming_intelligence as u

T=datetime(2026,12,11,8,tzinfo=timezone.utc);D=T.date();BASE='https://moveek.com';URL=BASE+'/phim/test/'
def soup(s):return BeautifulSoup(s,'html.parser')
def film(**kw):return dict(film_id='tmdb:42',title='Tấm',original_title='Tam',country='VN',release_date_vn='2027-02-06',status='In Production',source_url='https://www.themoviedb.org/movie/42',**kw)
def f(**kw):return {**film(),**kw}
def source(**kw):return {**dict(title='Phim mới',release_date_vn='2027-02-06',country='VN',source_url=URL,status='review',reason='awaiting independent source or TMDB match'),**kw}
def manual(**kw):return {**dict(project_id='manual:1',film_id='tmdb:42',title='Tấm',stage='Đã công bố',source_url=URL,planned_release_date='2027-02-06',verification_status='public_verified'),**kw}
class Upcoming(unittest.TestCase):
 def annual(self,h,yr=2027):return u.annual_links(soup(h),BASE,yr,lambda s,url:u.moveek_url(url))
 def detail(self,h,annual=True,title='Test'):return u.moveek_detail(soup(h),URL,title,annual)
 def test_prefix(self):self.assertEqual(self.annual('<h1>Phim Việt Nam 2027</h1><a href="/phim/test/">06/02 Test</a>'),{URL:'Test'})
 def test_old(self):self.assertEqual(self.annual('<h1>Phim Việt Nam 2027</h1><h3><a href="/phim/test/">Test</a></h3><a href="/phim/sidebar/">Other</a>'),{URL:'Test'})
 def test_invalid_dates(self):self.assertEqual(self.annual('<h1>Phim Việt Nam 2027</h1><a href="/phim/test/">31/02 Test</a><a href="/phim/test/">01/01/2028 Test</a>'),{})
 def test_wrong_heading(self):self.assertEqual(self.annual('<h1>Phim Việt Nam 2026</h1><a href="/phim/test/">06/02 Test</a>'),{})
 def test_foreign_url(self):self.assertEqual(self.annual('<h1>Phim Việt Nam 2027</h1><a href="https://evil.com/phim/test/">06/02 Test</a>'),{})
 def test_general(self):self.assertEqual(u.general_links(soup('<h1>Phim sắp chiếu</h1><a href="/phim/test/">06/02 Test</a>'),BASE),{URL:'Test'})
 def test_inline(self):self.assertEqual(self.detail('<h1>Test</h1><p>Dự kiến khởi chiếu 06/02/2027</p><h2>Thông tin phim</h2><dt>Khởi chiếu</dt><dd>06/02/2027</dd>')['release_date_vn'],'2027-02-06')
 def test_country(self):
  h='<h1>Test</h1><p>Khởi chiếu</p><p>06/02/2027</p>'
  self.assertIsNone(self.detail(h,False));self.assertIsNone(self.detail(h+'<p>Quốc gia: Mỹ</p>'));self.assertEqual(self.detail(h+'<p>Quốc gia</p><p>Việt Nam</p>',False)['country'],'VN')
 def test_ambiguous(self):self.assertIsNone(self.detail('<h1>Test</h1><p>Khởi chiếu 06/02/2027</p><p>Khởi chiếu 07/02/2027</p>'))
 def test_related(self):self.assertEqual(self.detail('<h1>Test</h1><p>Khởi chiếu 06/02/2027</p><h2>Phim đang chiếu khác</h2><p>Khởi chiếu 07/02/2027</p>')['release_date_vn'],'2027-02-06')
 def test_legacy_detail(self):self.assertEqual(self.detail('<h1>Test</h1><p>06/02/2027</p>')['release_date_vn'],'2027-02-06')
 def test_wrong_title(self):self.assertIsNone(self.detail('<h1>Other</h1><p>06/02/2027</p>'))
 def test_range(self):
  w=u.long_windows(T);self.assertEqual(w[0],(D+timedelta(days=1),D+timedelta(days=30)));self.assertEqual(w[-1][1],D+timedelta(days=730));self.assertEqual(w[2][0],w[0][1]+timedelta(days=1))
 def test_projection(self):self.assertEqual(u.visible_projects([film()],[],D)[0]['planned_release_date'],'2027-02-06')
 def test_undated(self):self.assertEqual(u.visible_projects([f(release_date_vn='',release_date_world='2027-02-06')],[],D)[0]['planned_release_date'],'')
 def test_not_upcoming(self):
  for row in [f(release_date_vn='2026-01-01'),f(status='Released'),f(country='US'),f(release_date_vn='2029-01-01'),f(release_date_vn='',status='Rumored'),f(release_date_vn='',release_date_world='2025-01-01')]:self.assertEqual(u.visible_projects([row],[],D),[])
 def test_manual_wins(self):self.assertEqual(u.visible_projects([film()],[manual()],D),[manual()])
 def test_manual_alias(self):self.assertEqual(u.visible_projects([f(original_title='Other')],[manual(film_id='',title='Other')],D),[manual(film_id='',title='Other')])
 def test_source_claim(self):
  p=u.source_project(source(),D,T.isoformat());self.assertIn('1 nguồn',p['stage']);self.assertEqual(len(u.visible_projects([], [p],D)),1);self.assertEqual(len(u.visible_projects([f(title='Phim mới')],[p],D)),1)
 def test_source_conflict(self):
  a=u.source_project(source(),D,T.isoformat());b={**a,'project_id':u.PREFIX+'moveek:b','planned_release_date':'2027-02-07'};self.assertEqual(u.visible_projects([], [a,b],D),[])
 def test_auto_reject(self):
  p=u.project_for(film(),D);self.assertEqual(u.visible_projects([film()],[{**p,'verification_status':'rejected'}],D),[])
 def test_no_leak(self):self.assertNotIn('notes',u.FIELDS);self.assertNotIn('funding_need',u.FIELDS)
 def test_sync(self):
  db={'FILMS':[film()],'UPCOMING_PROJECTS':[]};writes=[]
  def read(b,n):return deepcopy(db[n])
  def write(b,n,rows):
   old={r['project_id']:r for r in db[n]}
   for r in rows:old.setdefault(r['project_id'],{}).update(r)
   db[n]=list(old.values());writes.extend(rows)
  u.sync(None,read,write,T);self.assertEqual(len(writes),1);u.sync(None,read,write,T);self.assertEqual(len(writes),1)
  db['FILMS']=[f(status='Released')];u.sync(None,read,write,T);self.assertEqual(db['UPCOMING_PROJECTS'][0]['verification_status'],'archived')
 def test_stage_sources(self):
  db={'UPCOMING_PROJECTS':[],'REVIEW_QUEUE':[]}
  def read(b,n):return deepcopy(db[n])
  def write(b,n,rows):
   k='project_id' if n=='UPCOMING_PROJECTS' else 'review_id';old={r[k]:r for r in db[n]}
   for r in rows:old.setdefault(r[k],{}).update(r)
   db[n]=list(old.values())
  self.assertEqual(u.stage_sources(None,[source()],{},read,write,T),1);self.assertEqual(u.stage_sources(None,[source()],{},read,write,T),0)
  self.assertEqual(u.stage_sources(None,[source(release_date_vn='2027-02-07')],{},read,write,T),1);self.assertEqual(db['UPCOMING_PROJECTS'][0]['verification_status'],'review');self.assertEqual(db['UPCOMING_PROJECTS'][0]['planned_release_date'],'2027-02-06');self.assertEqual(len(db['REVIEW_QUEUE']),1)
  self.assertEqual(u.stage_sources(None,[source()],{},read,write,T),0)
if __name__=='__main__':unittest.main()
