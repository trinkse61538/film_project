import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import press_expansion as p
F={'film_id':'tmdb:210626','title':'Mỹ Nhân Kế','original_title':'Mỹ Nhân Kế','release_year':'2013','release_date_vn':'2013-03-13','country':'VN'}
N={'title':'“Mỹ Nhân Kế” đạt tổng doanh thu 57 tỷ đồng tại Việt Nam','source_url':'https://vnexpress.net/example','published_at':'2013-12-27'}
class Expansion(unittest.TestCase):
 def test_seed(self):
  r=p.seed_candidates([F],2013,2013,set(),'2026-12-10');self.assertEqual(len(r),1);self.assertEqual(r[0]['value'],'57000000000');self.assertEqual(r[0]['approval'],'pending')
 def test_already_known(self):self.assertFalse(p.seed_candidates([F],2013,2013,{F['film_id']},'2026-12-10'))
 def test_country(self):self.assertFalse(p.seed_candidates([{**F,'country':'US'}],2013,2013,set(),'2026-12-10'))
 def test_wrong_identity(self):self.assertFalse(p.seed_candidates([{**F,'title':'Khác','original_title':'Khác'}],2013,2013,set(),'2026-12-10'))
 def test_out_of_range(self):self.assertFalse(p.seed_candidates([F],2014,2018,set(),'2026-12-10'))
 def test_prior_decisions(self):
  for approval in ('pending','approved','rejected'):
   old=p.seed_candidates([F],2013,2013,set(),'2026-12-10')[0];old['approval']=approval
   self.assertFalse(p.stage([F],set(),[old],[],2013,2013,'2026-12-10'))
 def test_headline(self):
  rows=p.headline_candidates([N],[F],2013,2013,set(),'2026-12-10');self.assertEqual(len(rows),1);self.assertEqual(rows[0]['value'],'57000000000');self.assertEqual(rows[0]['approval'],'pending')
 def test_unsafe_headline(self):
  for title in ['“Mỹ Nhân Kế” đạt tổng doanh thu 57 tỷ đồng toàn cầu','“Mỹ Nhân Kế” thu 57 tỷ đồng tại Việt Nam','“Mỹ Nhân Kế” đạt tổng doanh thu hơn 57 tỷ đồng tại Việt Nam','“Mỹ Nhân Kế” dự kiến đạt tổng doanh thu 57 tỷ đồng tại Việt Nam','“Mỹ Nhân Kế” thu 57 tỷ đồng tại Việt Nam hôm nay']:
   self.assertFalse(p.headline_candidates([{**N,'title':title}],[F],2013,2013,set(),'2026-12-10'))
 def test_ambiguous(self):self.assertFalse(p.headline_candidates([N],[F,{**F,'film_id':'other','release_year':'2025'}],2013,2013,set(),'2026-12-10'))
 def test_host(self):
  for u in ('https://vnexpress.net.evil.example/x','https://vnexpress.net@evil.example/x','http://vnexpress.net/x','https://vnexpress.net/'):
   self.assertFalse(p.trusted(u))
 def test_date(self):
  for day in ('','2012-01-01','2027-01-01'):
   self.assertFalse(p.headline_candidates([{**N,'published_at':day}],[F],2013,2013,set(),'2026-12-10'))
 def test_no_duplicate_candidate(self):self.assertEqual(len(p.stage([F],set(),[],[N,N],2013,2013,'2026-12-10',True)),1)
