import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import live_priority as p
import release_watch as w
T=datetime(2026,12,10,6,17,tzinfo=timezone.utc)
F=dict(film_id='tmdb:sample',title='Mẹ Mìn',original_title='Mẹ Mìn',release_year='2026',release_date_vn='2026-12-02',country='VN',director='Jack Carry On')
R=dict(title='Mẹ Mìn: Giao Kèo Với Quỷ',release_date_vn='2026-11-27',country='',director='',amount=34394827272)
class TestLivePriority(unittest.TestCase):
 def test_curated(self):
  self.assertEqual(p.curated_url(F,[F]),p.ME_NEW);self.assertEqual(p.match_me(R,p.ME_URL,[F]),F)
 def test_duplicate_rejected(self):self.assertIsNone(p.match_me(R,p.ME_URL,[F,{**F,'film_id':'other'}]))
 def test_wrong_identity(self):
  for r in [{**R,'title':'Mẹ Mìn 2'},{**R,'director':'Other'},{**R,'country':'US'},{**R,'release_date_vn':'2026-11-28'}]:self.assertIsNone(p.match_me(r,p.ME_URL,[F]))
  self.assertIsNone(p.match_me(R,p.ME_URL+'?period=day',[F]));self.assertIsNone(p.match_me(R,p.ME_URL,[{**F,'release_date_vn':'2026-12-03'}]))
 def test_new_alias(self):
  r=dict(title=R['title'],country='VN',director='Jack Carry On',source_year='2026');self.assertEqual(p.match_me_new(r,p.ME_NEW,[F]),F);self.assertIsNone(p.match_me_new({**r,'director':''},p.ME_NEW,[F]))
 def test_recent_window(self):
  self.assertTrue(p.recent(F,T));self.assertFalse(p.recent({**F,'release_date_vn':'2026-12-11'},T));self.assertFalse(p.recent({**F,'release_date_vn':'2026-11-09'},T));self.assertTrue(p.recent({**F,'release_date_vn':'2026-11-10'},T))
 def test_priority_order(self):
  self.assertLess(p.priority_key(F,set(),T),p.priority_key(F,{F['film_id']},T));self.assertLess(p.priority_key(F,{'tmdb:sample'},T),p.priority_key({**F,'release_date_vn':'2026-10-10'},set(),T))
 def test_slots(self):
  self.assertEqual(p.live_slot(T),('2026-12-10','2'));self.assertNotEqual(p.live_slot(T),p.live_slot(T+timedelta(hours=6)));self.assertNotEqual(p.live_slot(T),p.live_slot(T+timedelta(days=1)))
 def test_source_window(self):
  self.assertEqual([(str(a),str(b)) for a,b in w.windows(T)],[('2026-12-11','2027-01-09'),('2026-11-10','2026-12-10')])
 def test_list_near_term(self):
  h='<h1>Phim sắp chiếu</h1><div>01/01 <a href="/phim/a/">A</a></div><div>22/01 <a href="/phim/b/">B</a></div><div>11/12 <a href="https://other.com/phim/c/">C</a></div>'
  self.assertEqual(w.priority_links(h,'https://moveek.com/sap-chieu/','phim sap chieu',T),{'/phim/a'})
  self.assertEqual(w.priority_links(h,'https://moveek.com/sap-chieu/','phim dang chieu',T),set())
 def test_list_current(self):
  self.assertEqual(w.priority_links('<h1>Phim đang chiếu</h1><a href="/phim/me-min/">Mẹ Mìn</a><a href="/phim/x/?foo=1">x</a>','https://moveek.com/dang-chieu/','phim dang chieu',T),{'/phim/me-min'})
 def test_list_priority(self):
  k=w.priority_job('https://moveek.com/phim/a/','New',{}, {'/phim/a'},T,'');other=w.priority_job('https://moveek.com/phim/b/','Other',{}, {'/phim/a'},T,'');self.assertLess(k,other)
 def test_generic_legacy(self):
  html='<h3>Mẹ Mìn: Giao Kèo Với Quỷ</h3><div>Doanh số</div><h3>34,394,827,272₫</h3>'
  self.assertEqual(p.generic_detail_amount(html,R,p.ME_URL),R['amount']);self.assertIsNone(p.generic_detail_amount(html+'<div>Doanh thu cuối tuần</div>',R,p.ME_URL));self.assertIsNone(p.generic_detail_amount(html+'<input type="date">',R,p.ME_URL));self.assertIsNone(p.generic_detail_amount(html+html,R,p.ME_URL))
 def test_generic_default_off(self):
  with patch.dict('os.environ',{'BOV_LEGACY_DETAIL_TOTAL_ALLOWED':'false'}):self.assertFalse(p.allow_generic())
 def test_pending_idempotent(self):
  db=[]
  def read(b,n):return list(db)
  def write(b,n,rows):self.assertEqual(n,'SOURCE_IMPORT');db.extend(rows)
  self.assertTrue(p.stage_candidate(None,F,123,'2026-12-10',p.ME_URL,'review',read,write));self.assertEqual(db[0]['approval'],'pending');self.assertFalse(p.stage_candidate(None,F,456,'2026-12-10',p.ME_URL,'review',read,write));self.assertEqual(len(db),1)
 def test_recent_due(self):
  row=dict(film_id=F['film_id'],snapshot_id='bov149v1:x',source_url=p.ME_URL,revenue_vnd='1000',scope='VN',revenue_period='total',as_of='2026-12-10',captured_at=T.isoformat())
  self.assertFalse(p.priority_due(F,[row],{},T,lambda *a:True));self.assertTrue(p.priority_due(F,[row],{},T+timedelta(hours=6),lambda *a:False))
 def test_listing_evidence_expiry(self):
  row=dict(title=R['title'],source_url=p.ME_PROOF,release_date_vn='2026-12-02',country='VN');sig=w.listing_signal(row,{F['film_id']:F},T);self.assertEqual(p.listed_ids([sig],T),{F['film_id']});self.assertEqual(p.listed_ids([sig],T+timedelta(hours=24)),set());self.assertIsNone(w.listing_signal({**row,'release_date_vn':'2026-12-11'},{F['film_id']:F},T))
 def test_listed_older(self):
  f={**F,'release_date_vn':'2026-10-30'};self.assertFalse(p.active(f,T));self.assertTrue(p.active(f,T,{F['film_id']}));self.assertFalse(p.active({**f,'release_date_vn':'2026-01-01'},T,{F['film_id']}))
if __name__=='__main__':unittest.main()
