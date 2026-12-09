import unittest, os
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
import film_discovery as d
from film_identity import resolve_tmdb
from schema import SCHEMA
from multi_revenue import SourceStop,PageError
M=d.MOVE+'/phim/bong-ma-nha-hat/'
G=d.GALAXY_SEEDS[0]
C=d.CINE+'/movies/Miss-Phantom.htm'
TITLE='Bóng Ma Nhà Hát'; DAY='2026-09-18'
LIST='<h1>Phim Việt Nam 2026</h1><h3><a href="/phim/bong-ma-nha-hat/">Bóng Ma Nhà Hát</a></h3><a href="/phim/foreign/">Foreign sidebar</a>'
MOVE='<h1>Bóng Ma Nhà Hát</h1><p>Comedy, Romance, Horror</p><p>18/09/2026</p>'
GAL='<h1>Bóng Ma Nhà Hát</h1><p>18/09/2026</p><p>Quốc gia:Việt Nam</p><p>Đạo diễn</p><p>Lê Công Sơn</p><p>97 Phút</p>'
CINE='<h1>Phim điện ảnh Việt Nam phát hành năm 2026</h1><a href="/movies/Miss-Phantom.htm">Phim Việt T16</a><a href="/movies/Miss-Phantom.htm">Bóng Ma Nhà Hát</a>'
CD='<h1>Bóng Ma Nhà Hát (2026)</h1><a href="/movies/nations/vietnam/">Việt Nam</a><p>Phát hành tại Việt Nam</p><p>18 Tháng 09, 2026</p>'
NOW=datetime(2026,12,9,tzinfo=timezone.utc)

def f(fid='filmos:abc',**kw):return dict(film_id=fid,title=TITLE,release_year='2026',release_date_vn=DAY,country='VN',**kw)
def tmdb_record():return dict(id=42,title=TITLE,original_title=TITLE,release_date=DAY,production_countries=[{'iso_3166_1':'VN'}],release_dates={'results':[{'iso_3166_1':'VN','release_dates':[{'type':3,'release_date':DAY+'T00:00:00Z'}]}]},credits={'crew':[{'id':1,'name':'Lê Công Sơn','job':'Director'}]})
class Discovery(unittest.TestCase):
 def setUp(self):
  self.data={};self.calls=[]
  self.env=patch.dict(os.environ,{'MOVEEK_ALLOWED':'true','CINEMATONE_ALLOWED':'false','GALAXY_DISCOVERY_ALLOWED':'true','TMDB_ALLOWED':'false'});self.env.start();self.addCleanup(self.env.stop)
  def read(b,t):return deepcopy(self.data.get(t,[]))
  def up(b,t,rs):
   k=SCHEMA[t][0];old={r[k]:r for r in self.data.get(t,[])}
   for r in rs:old.setdefault(r[k],{}).update({a:v for a,v in r.items() if v!=''})
   self.data[t]=list(old.values())
   return len(rs)
  for name in ('film_discovery','coverage'):
   a=patch(name+'.read_rows',read);a.start();self.addCleanup(a.stop);a=patch(name+'.upsert',up);a.start();self.addCleanup(a.stop)
 def get(self,u):
  self.calls.append(u)
  if u==d.MOVE+'/phim-viet-nam-2026/':return LIST
  if u==M:return MOVE
  if u==G:return GAL
  if u==d.CINE+'/movies/nations/vietnam/2026.htm':return CINE
  if u==C:return CD
  raise PageError('404')
 def run_it(self,**kw):return d.run(None,2026,2026,fetchers={s:self.get for s in d.FLAGS},clock=NOW,**kw)
 def test_moveek_links(self):self.assertEqual(d.list_links('MOVEEK',LIST,d.MOVE,2026),{M:TITLE})
 def test_cine_links(self):self.assertEqual(d.list_links('CINEMATONE',CINE,d.CINE,2026),{C:TITLE})
 def test_detail_dates(self):
  for source,html,url,title in [('MOVEEK',MOVE,M,TITLE),('CINEMATONE',CD,C,TITLE),('GALAXY',GAL,G,'')]:self.assertEqual(d.parse_detail(source,html,url,title)['release_date_vn'],DAY)
 def test_wrong_title_or_foreign(self):
  self.assertIsNone(d.parse_detail('MOVEEK',MOVE,M,'Other film'));self.assertIsNone(d.parse_detail('GALAXY',GAL.replace('Việt Nam','Mỹ'),G));self.assertIsNone(d.parse_detail('CINEMATONE',CD.replace('Việt Nam</a>','Hoa Kỳ</a>'),C,TITLE))
 def test_ambiguous_dates(self):self.assertIsNone(d.parse_detail('MOVEEK',MOVE+'<p>19/09/2026</p>',M,TITLE))
 def test_hidden_link(self):self.assertEqual(d.list_links('MOVEEK',LIST+'<h3 hidden><a href="/phim/hidden/">Hidden</a></h3>',d.MOVE,2026),{M:TITLE})
 def test_wrong_list(self):
  with self.assertRaises(PageError):d.list_links('MOVEEK',LIST.replace('2026','2025'),d.MOVE,2026)
 def test_two_sources_create_once(self):
  self.assertEqual(self.run_it(),1);r=self.data['FILMS'][0];self.assertTrue(r['film_id'].startswith('filmos:'));self.assertEqual(r['director'],'Lê Công Sơn');self.assertEqual(r['release_date_vn'],DAY);self.assertEqual(self.run_it(),0);self.assertEqual(len(self.data['FILMS']),1);self.assertTrue(all(x['status']=='linked' for x in self.data['FILM_DISCOVERY']));self.assertNotIn('BOX_OFFICE',self.data)
 def test_one_source_review(self):
  os.environ['GALAXY_DISCOVERY_ALLOWED']='false';self.assertEqual(self.run_it(),0);self.assertEqual(self.data['FILM_DISCOVERY'][0]['status'],'review')
 def test_moveek_cine_create(self):
  os.environ.update(GALAXY_DISCOVERY_ALLOWED='false',CINEMATONE_ALLOWED='true');self.assertEqual(self.run_it(),1)
 def test_existing_no_duplicate(self):
  self.data['FILMS']=[f('tmdb:42')];self.assertEqual(self.run_it(),0);self.assertEqual(len(self.data['FILMS']),1);self.assertTrue(all(x['film_id']=='tmdb:42' for x in self.data['FILM_DISCOVERY']))
 def test_conflict_no_duplicate(self):
  self.data['FILMS']=[{**f('tmdb:42'),'release_date_vn':'2026-09-19'}];self.assertEqual(self.run_it(),0);self.assertTrue(all(x['status']=='review' for x in self.data['FILM_DISCOVERY']))
 def test_block_no_bypass(self):
  def blocked(u):raise SourceStop('HTTP 403')
  self.assertEqual(d.run(None,2026,2026,fetchers={'MOVEEK':blocked,'GALAXY':self.get},clock=NOW),0);self.assertTrue(any(x['source']=='MOVEEK_STOP_143' for x in self.data['CRAWL_LOG']))
 def test_targeted_tmdb(self):
  os.environ.update(TMDB_ALLOWED='true',GALAXY_DISCOVERY_ALLOWED='false')
  def get(path,**kw):return {'results':[{'id':42,'title':TITLE}]} if path=='search/movie' else tmdb_record()
  self.assertEqual(self.run_it(tmdb_fetch=get),1);self.assertEqual(self.data['FILMS'][0]['film_id'],'tmdb:42')
 def test_later_tmdb_preserves_id(self):
  self.run_it();fid=self.data['FILMS'][0]['film_id'];os.environ['TMDB_ALLOWED']='true'
  def get(path,**kw):return {'results':[{'id':42,'title':TITLE}]} if path=='search/movie' else tmdb_record()
  self.assertEqual(d.run(None,2026,2026,fetchers={s:self.get for s in d.FLAGS},clock=NOW+timedelta(days=2),tmdb_fetch=get),0);self.assertEqual(len(self.data['FILMS']),1);self.assertEqual(self.data['FILMS'][0]['film_id'],fid);self.assertEqual(self.data['FILMS'][0]['tmdb_id'],'42');self.assertEqual(self.data['FILM_CREDITS'][0]['film_id'],fid);self.assertEqual(self.data['FILM_METADATA'][0]['film_id'],fid)
 def test_resolve_conflict_and_exact(self):
  local=f();r=f('tmdb:42',tmdb_id='42');self.assertEqual(resolve_tmdb(r,{local['film_id']:local}),'filmos:abc');self.assertIsNone(resolve_tmdb({**r,'release_date_vn':'2026-09-19'},{local['film_id']:local}));self.assertIsNone(resolve_tmdb({**r,'country':'US'},{local['film_id']:local}))
if __name__=='__main__':unittest.main()
