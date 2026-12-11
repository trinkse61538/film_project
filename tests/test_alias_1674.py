import unittest, os, copy
from datetime import date
from unittest.mock import patch
import project_aliases as a
import upcoming_intelligence as u
T=date(2026,12,11)
D='2027-02-06'
F=dict(film_id='tmdb:1714304',title='Loạn Thế',original_title='Loạn Thế',country='VN',status='Planned',release_date_vn=D,source_url='https://www.themoviedb.org/movie/1714304',updated_at='2026-12-11T10:00:00Z')
K=dict(F,film_id='tmdb:1748399',title='Thám tử Kiên: Lời nguyền Hoàng kim',original_title='Thám tử Kiên: Lời nguyền Hoàng kim',source_url='https://www.themoviedb.org/movie/1748399')
P=dict(project_id='up1672:calendar:moveek:loan',title='Loạn Thế: Nghĩa Khí Anh Hùng',film_id='',planned_release_date=D,stage='Lịch dự kiến',verification_status='public_verified',source_url='https://moveek.com/phim/loan-the/',updated_at='2026-12-11T10:00:00Z')
Q=dict(P,project_id='up1672:calendar:moveek:kien',title='Thám Tử Kiên 2: Lời Nguyền Hoàng Kim',source_url='https://moveek.com/phim/tham-tu-kien-2-loi-nguyen-hoang-kim/')
class AliasTest(unittest.TestCase):
 def setUp(self):
  p=patch.dict(os.environ,{'MOVEEK_ALLOWED':'true','CINEMATONE_ALLOWED':'true','CINELINK_DISCOVERY_ALLOWED':'true'});p.start();self.addCleanup(p.stop)
 def project(self,films,projects):return u.visible_projects(films,projects,T)
 def test_two_confirmed_aliases(self):
  r=self.project([F,K],[P,Q]);self.assertEqual(len(r),2);self.assertEqual({x['film_id'] for x in r},{F['film_id'],K['film_id']});self.assertEqual({x['alternate_titles'] for x in r},{P['title'],Q['title']})
 def test_inputs_immutable(self):
  films=copy.deepcopy([F,K]);projects=copy.deepcopy([P,Q]);self.project(films,projects);self.assertEqual(films,[F,K]);self.assertEqual(projects,[P,Q])
 def test_candidate_not_promoted(self):
  r=self.project([F],[dict(P,verification_status='candidate')]);self.assertEqual(len(r),1);self.assertFalse(r[0].get('alternate_titles'))
 def test_wrong_path_not_merged(self):self.assertEqual(len(self.project([F],[dict(P,source_url='https://moveek.com/phim/other/')])),2)
 def test_explicit_other_id_not_merged(self):
  other=dict(F,film_id='tmdb:99999',title=P['title'],original_title=P['title']);r=self.project([F,other],[dict(P,film_id=other['film_id'])]);self.assertEqual(len(r),2);self.assertFalse(any(x.get('alternate_titles') for x in r))
 def test_same_alias_other_id_collision(self):
  other=dict(F,film_id='tmdb:99999',title=P['title'],original_title=P['title']);r=self.project([F,other],[P]);self.assertEqual(len(r),2)
 def test_no_anchor_no_merge(self):self.assertEqual(len(self.project([], [P])),1)
 def test_rejected_not_merged(self):
  r=self.project([F],[dict(P,verification_status='rejected')]);self.assertFalse(r[0].get('alternate_titles'))
 def test_date_disagreement_keeps_official(self):
  r=self.project([F],[dict(P,planned_release_date='2027-03-01')]);self.assertEqual(len(r),1);self.assertEqual(r[0]['planned_release_date'],D);self.assertIn('lịch khác',r[0]['identity_note'])
 def test_unrelated_sequel_not_merged(self):
  r=self.project([K],[dict(Q,title='Thám Tử Kiên 3: Lời Nguyền Hoàng Kim',source_url='https://moveek.com/phim/tham-tu-kien-3/')]);self.assertEqual(len(r),2)
 def test_original_title(self):
  r=self.project([dict(F,original_title='The Other Title')],[]);self.assertEqual(r[0]['alternate_titles'],'The Other Title')
 def test_same_normalized_not_alias(self):
  r=self.project([dict(F,original_title='LOẠN THẾ')],[]);self.assertFalse(r[0].get('alternate_titles'))
 def test_manual_wins(self):
  m=dict(P,project_id='manual:1',title='Loạn Thế',film_id=F['film_id'],stage='Đã duyệt',source_url='https://example.org/film');r=self.project([F],[P,m]);self.assertEqual(len(r),1);self.assertEqual(r[0]['project_id'],'manual:1');self.assertEqual(r[0]['stage'],'Đã duyệt')
 def test_stable_order(self):self.assertEqual(self.project([F,K],[P,Q]),self.project([F,K],[Q,P]))
 def test_blocked_alias(self):
  r=self.project([F],[P,dict(P,project_id='review:2',verification_status='review')]);self.assertFalse(any(x.get('alternate_titles') for x in r))
 def test_known_first_film_not_merged(self):
  first=dict(K,film_id='tmdb:1448353',title='Thám Tử Kiên: Kỳ Án Không Đầu',original_title='Thám Tử Kiên: Kỳ Án Không Đầu',status='Released',release_date_vn='2025-04-25');r=self.project([K,first],[Q]);self.assertEqual(len(r),1);self.assertEqual(r[0]['film_id'],K['film_id'])
if __name__=='__main__':unittest.main()
