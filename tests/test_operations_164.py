import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
import reliable_live as r
T=datetime(2026,12,11,7,0,tzinfo=timezone.utc)
U='https://v1.boxofficevietnam.com/movie/con-mat-thu-ba/'
S={'result':'legacy_total_or_identity_unconfirmed_162','updated_at':(T-timedelta(hours=1)).isoformat(),'next_due':(T+timedelta(hours=11)).isoformat()}
I={'film_id':'f','source_url':U,'kind':'revenue','scope':'VN','revenue_period':'total','as_of':'2026-12-11','approval':'approved','result':'applied','import_id':'live161:x'}
class Operations(unittest.TestCase):
 def health(self,*logs):return r.health_status([dict(status=s,message=m) for s,m in logs],[])
 def test_actual_135(self):self.assertEqual(self.health(('skipped','eligible=16; source_cooldown=1'),('skipped','cooldown=16; eligible=16')),'cooldown')
 def test_cooldown_only(self):self.assertEqual(self.health(('skipped','cooldown=3; eligible=3')),'cooldown')
 def test_actual_failure(self):self.assertEqual(self.health(('skipped','source_cooldown=1'),('failed','attempted=14; legacy_total_or_identity_unconfirmed_164=13; page_error=1')),'no_new_degraded')
 def test_blocked(self):self.assertEqual(self.health(('failed','source_unavailable=1')),'no_new_degraded')
 def test_unchanged(self):self.assertEqual(self.health(('success','attempted=1; verified=1; duplicate_slot_amount=1')),'no_change')
 def test_no_due(self):self.assertEqual(self.health(('skipped','eligible=0')),'no_new')
 def test_retry_migration(self):
  with patch.dict('os.environ',{'BOV_LEGACY_TOTAL_V162_ALLOWED':'true'}):
   self.assertTrue(r.recheck_opt_in(U,S,'f',[I],T))
   self.assertTrue(r.recheck_opt_in(U,S,'f',[{**I,'approval':'pending','result':'review: v1.6.2: nhãn Doanh số trang chi tiết'}],T))
   for i in [{**I,'approval':'rejected'},{**I,'film_id':'other'},{**I,'source_url':U+'x'},{**I,'as_of':'2026-12-10'},{**I,'import_id':'other:x'}]:self.assertFalse(r.recheck_opt_in(U,S,'f',[i],T))
   for reason in ['legacy_total_or_identity_unconfirmed_164','HTTP 404','HTTP 502','blocked','source_unavailable','decrease_review']:self.assertFalse(r.recheck_opt_in(U,{**S,'result':reason},'f',[I],T))
   self.assertFalse(r.recheck_opt_in(U,S,'f',[],T));self.assertFalse(r.recheck_opt_in(U,S,'f',[I],T+timedelta(days=1)))
   self.assertTrue(r.recheck_opt_in(U,{**S,'result':'legacy_awaiting_opt_in_164'},'f',[],T))
 def test_permission_off(self):
  with patch.dict('os.environ',{'BOV_LEGACY_TOTAL_V162_ALLOWED':'false'}):self.assertFalse(r.recheck_opt_in(U,S,'f',[I],T))
 def test_public_cooldown(self):self.assertEqual(r.public_health([],[],[dict(source='LIVE_HEALTH_162',finished_at=T.isoformat(),status='cooldown',rows_written='0')],T)['status'],'cooldown')
if __name__=='__main__':unittest.main()
