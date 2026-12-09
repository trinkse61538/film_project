import os, unittest
from unittest.mock import patch
from copy import deepcopy
import multi_revenue as m
from schema import SCHEMA
from test_multi_revenue import HTML, U, F
class ExpansionTests(unittest.TestCase):
 def test_dtp_compact_cards(self):
  rows=m.parse_dtp('<div>#1 2024 MaiĐD: Trấn Thành 551 tỷ đồng Chi tiết →#2 2021 Bố GiàĐD: Trấn Thành 427 tỷ đồng Chi tiết →</div>')
  self.assertEqual([r['title'] for r in rows],['Mai','Bố Già']);self.assertTrue(all(not r['as_of'] for r in rows))
 def test_scan_later_year_when_first_empty(self):
  data={'FILMS':[F,{**F,'film_id':'x','title':'X','release_year':'2025','release_date_vn':'2025-01-01'}]}
  urls=[]
  def read(b,t):return deepcopy(data.get(t,[]))
  def up(b,t,rs):
   k=SCHEMA[t][0];old={r[k]:r for r in data.get(t,[])}
   for r in rs:old.setdefault(r[k],{}).update(r)
   data[t]=list(old.values())
  def get(u):
   urls.append(u)
   if u.endswith('/2024.htm'):return '<a href="/movies/Mai-Movie-2024.htm">Mai (2024)</a>'
   if u.endswith('/2025.htm'):return '<a href="/movies/X-2025.htm">X</a><a href="/movies/Unknown-2025.htm">Unknown</a>'
   if u==U:return HTML
   if u.endswith('/X-2025.htm'):return HTML.replace('Mai-Movie-2024','X-2025').replace('Mai (2024)','X (2025)').replace('10/02/2024','01/01/2025').replace('/24','/25')
   return HTML.replace('Mai-Movie-2024','Unknown-2025').replace('Mai (2024)','Unknown (2025)').replace('10/02/2024','01/01/2025').replace('/24','/25')
  with patch.object(m,'read_rows',read),patch.object(m,'upsert',up),patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true','DOANHTHUPHIM_ALLOWED':'false','PRESS_REVENUE_ALLOWED':'false'}):
   self.assertEqual(m.run(None,2024,2025,fetchers={'CINEMATONE':get}),2)
   self.assertTrue(any(u.endswith('/2025.htm') for u in urls))
   self.assertEqual(len(data['BOX_OFFICE']),2)
   self.assertTrue(any(r['title']=='Unknown' and r['status']=='review' for r in data['REVENUE_EVIDENCE']))
   self.assertEqual(m.run(None,2024,2025,fetchers={'CINEMATONE':get}),0)
 def test_undated_never_published(self):
  with patch.dict(os.environ,{'DOANHTHUPHIM_ALLOWED':'true'}):
   row=m.evidence(m.parse_dtp('<div>#1 2024 MaiĐD: Trấn Thành 551 tỷ đồng Chi tiết</div>')[0],[F],'now')
   self.assertEqual(row['status'],'review');self.assertEqual(m.publish_candidates([row],[F],[]),[])
