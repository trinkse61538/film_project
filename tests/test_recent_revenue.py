import os,unittest
from unittest.mock import patch
import multi_revenue as m
import revenue as b
from test_multi_revenue import F,HTML,U
from test_revenue import T
D='<time>31/12/2025</time><p>Phòng vé trong nước</p><p>Điểm tên top 10 phim Việt đạt doanh thu cao trong năm 2025 lần lượt là: Mưa đỏ (714 tỷ đồng), Lật mặt 8: Vòng tay nắng (232 tỷ đồng), Mang mẹ đi bỏ (171 tỷ đồng).</p><p>Danh sách này gồm những cái tên như: Mưa trên cánh bướm (647 triệu đồng), Đồi hành xác (2,1 tỷ đồng).</p>'
P='<time>09/12/2026</time><p>doanh thu phim Việt</p><p>Ở nhóm cuối, Bẫy tiền thu khoảng 2,9 tỷ đồng, Bóng ma nhà hát 2,5 tỷ đồng, Một thời ta đã yêu khoảng 2 tỷ đồng.</p>'
class Recent(unittest.TestCase):
 def test_recent_press(self):
  rows=m.parse_recent_press(D,m.DANTRI,'DANTRI');self.assertEqual(len(rows),5);self.assertEqual(rows[0]['revenue_vnd'],'714000000000');self.assertEqual(rows[-1]['revenue_vnd'],'2100000000');self.assertEqual(rows[0]['as_of'],'2025-12-31')
 def test_no_scope_or_date(self):
  self.assertEqual(m.parse_recent_press(D.replace('Phòng vé trong nước','Phòng vé quốc tế'),m.DANTRI,'DANTRI'),[]);self.assertEqual(m.parse_recent_press(D.replace('31/12/2025','01/12/2025'),m.DANTRI,'DANTRI'),[])
 def test_2026_press(self):
  self.assertEqual(len(m.parse_recent_press(P,m.TIENPHONG,'TIENPHONG')),3);self.assertEqual(m.parse_recent_press(P.replace('09/12/2026','08/12/2026'),m.TIENPHONG,'TIENPHONG'),[])
 def test_press_permission_and_no_overwrite(self):
  r=m.parse_recent_press(D,m.DANTRI,'DANTRI')[0];f={**F,'title':'Mưa Đỏ','release_year':'2025','release_date_vn':'2025-08-22'};e=m.evidence(r,[f],'now');self.assertEqual(e['status'],'verified')
  with patch.dict(os.environ,{'DANTRI_REVENUE_ALLOWED':'true'}):
   snapshots=m.publish_candidates([e],[f],[]);self.assertEqual(len(snapshots),1);self.assertEqual(m.publish_candidates([e],[f],snapshots),[])
  with patch.dict(os.environ,{'DANTRI_REVENUE_ALLOWED':'false'}):self.assertEqual(m.publish_candidates([e],[f],[]),[])
 def test_exact_date_cross_year(self):
  r={**m.parse_cine(HTML,U)[0],'release_year':'2025'};self.assertEqual(m.evidence(r,[F],'now')['status'],'verified');self.assertIsNone(m.match({**r,'release_year':'2026'},[F]));self.assertIsNone(m.match({**r,'release_date_vn':'2024-02-11'},[F]));self.assertIsNone(m.match(r,[F,{**F,'film_id':'other'}]))
 def test_priority_missing(self):
  q={'a':{'status':'pending','last_attempt':'2026-01-01'},'b':{'status':'pending','last_attempt':'2026-02-01'}};self.assertEqual(b.select_jobs(q,{}, {},set(),T,1,set(),priority_missing={'b'}),['b'])
 def test_disallowed_press(self):
  self.assertEqual(m.parse_recent_press(D,'https://example.org','DANTRI'),[])
