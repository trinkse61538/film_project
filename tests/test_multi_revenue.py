import unittest, os
from unittest.mock import patch
from copy import deepcopy
import multi_revenue as m
from schema import SCHEMA
U=m.CINE+'/movies/profit/Mai-Movie-2024.htm'
F={'film_id':'tmdb:1210973','title':'Mai','release_year':'2024','release_date_vn':'2024-02-10','country':'VN','director':'Trấn Thành'}
HTML='''<a href="/movies/Mai-Movie-2024.htm">Mai (2024)</a><div>Phát hành tại Việt Nam</div><div>10/02/2024</div><table><tr><th>Ngày cập nhật</th><th>Tuần</th><th>Việt Nam</th><th>Toàn thế giới</th><th>Tỷ giá</th></tr><tr><td>13/02/24</td><td>1</td><td>4.52 triệu</td><td>9.52 triệu</td><td>24,425</td></tr><tr><td>23/04/24</td><td>11</td><td>21.65 triệu</td><td>40 triệu</td><td>25,460</td></tr></table>'''
PRESS='<p>Box Office Vietnam tính đến hết ngày 20/12/2024.</p><h3>1. Móng vuốt: 3,88 tỷ đồng</h3><h3>2. Trà: 1,61 tỷ đồng</h3>'
class Tests(unittest.TestCase):
 def test_cine(self):
  r=m.parse_cine(HTML,U)[0];self.assertEqual(r['revenue_vnd'],'551209000000');self.assertEqual(r['as_of'],'2024-04-23');self.assertEqual(r['fx'],'25460');self.assertEqual(r['title'],'Mai')
 def test_world_only(self):self.assertEqual(m.parse_cine(HTML.replace('<th>Việt Nam</th>','<th>Hoa Kỳ</th>'),U),[])
 def test_no_fx(self):self.assertEqual(m.parse_cine(HTML.replace('25,460','-').replace('24,425','-'),U),[])
 def test_no_vn_date(self):self.assertEqual(m.parse_cine(HTML.replace('Phát hành tại Việt Nam','Phát hành lần đầu'),U),[])
 def test_missing_identity(self):self.assertEqual(m.parse_cine(HTML.replace('Mai (2024)','Mai'),U),[])
 def test_links(self):self.assertEqual(m.cine_links('<a href="/movies/Mai-Movie-2024.htm">Mai</a><a href="https://evil.com/movies/a.htm">X</a>',m.CINE),{U:'Mai'})
 def test_press(self):self.assertEqual({r['revenue_vnd'] for r in m.parse_press(PRESS)},{'3880000000','1610000000'});self.assertEqual(m.parse_press(PRESS.replace('20/12/2024','21/12/2024')),[])
 def test_dtp(self):
  r=m.parse_dtp('<div>#1 2024 Mai ĐD: Trấn Thành 551 tỷ đồng Chi tiết → #2 2025 X ĐD: Y hơn 12,5 tỷ đồng Chi tiết →</div>');self.assertEqual(len(r),2);self.assertEqual(r[0]['as_of'],'');self.assertEqual(r[1]['revenue_vnd'],'12500000000')
 def test_identity(self):
  r=m.parse_cine(HTML,U)[0];self.assertEqual(m.evidence(r,[F],'now')['status'],'verified');self.assertEqual(m.evidence(r,[{**F,'release_date_vn':'2024-02-11'}],'now')['status'],'review');self.assertIsNone(m.match(r,[F,{**F,'film_id':'x'}]));self.assertIsNone(m.match(r,[{**F,'country':'US'}]))
 def test_publish(self):
  r=m.evidence(m.parse_cine(HTML,U)[0],[F],'now')
  with patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true'}):
   s=m.publish_candidates([r],[F],[]);self.assertEqual(len(s),1);self.assertEqual(m.publish_candidates([r],[F],s),[]);self.assertEqual(m.publish_candidates([{**r,'status':'review'}],[F],[]),[]);self.assertEqual(m.publish_candidates([{**r,'as_of':''}],[F],[]),[]);self.assertEqual(m.publish_candidates([{**r,'source_url':'https://evil.com'}],[F],[]),[])
  with patch.dict(os.environ,{'CINEMATONE_ALLOWED':'false'}):self.assertEqual(m.publish_candidates([r],[F],[]),[])
 def test_conflict(self):
  r=m.evidence(m.parse_cine(HTML,U)[0],[F],'now')
  with patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true'}):self.assertEqual(m.publish_candidates([r,{**r,'revenue_vnd':'111111'}],[F],[]),[])
 def test_end_to_end(self):
  data={'FILMS':[F]}
  def read(b,t):return deepcopy(data.get(t,[]))
  def up(b,t,rows):
   k=SCHEMA[t][0];old={x[k]:x for x in data.get(t,[])}
   for r in rows:old.setdefault(r[k],{}).update(r)
   data[t]=list(old.values())
  def fetch(u):return HTML if u==U else '<a href="/movies/Mai-Movie-2024.htm">Mai</a>'
  with patch.object(m,'read_rows',read),patch.object(m,'upsert',up),patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true','DOANHTHUPHIM_ALLOWED':'false','PRESS_REVENUE_ALLOWED':'false'}):
   self.assertEqual(m.run(None,2024,2024,fetchers={'CINEMATONE':fetch}),1);self.assertEqual(m.run(None,2024,2024,fetchers={'CINEMATONE':fetch}),0);self.assertEqual(len(data['BOX_OFFICE']),1);self.assertEqual(len(data['BOX_OFFICE_LATEST']),1)
 def test_source_stop(self):
  with patch.object(m,'read_rows',return_value=[]),patch.object(m,'upsert'),patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true','DOANHTHUPHIM_ALLOWED':'false','PRESS_REVENUE_ALLOWED':'false'}):
   def stop(u):raise m.SourceStop('HTTP 403')
   self.assertEqual(m.run(None,2024,2024,fetchers={'CINEMATONE':stop}),0)
if __name__=='__main__':unittest.main()
