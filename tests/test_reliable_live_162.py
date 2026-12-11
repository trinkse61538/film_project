import unittest, os, tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
import reliable_live as r
import live_priority as p
T=datetime(2026,12,11,6,0,tzinfo=timezone.utc)
F=dict(film_id='tmdb:test',title='Con Mắt Thứ Ba',original_title='Con Mắt Thứ Ba',release_year='2026',release_date_vn='2026-12-04',country='VN',director='A')
U='https://v1.boxofficevietnam.com/movie/con-mat-thu-ba/'
R=dict(title=F['title'],release_date_vn=F['release_date_vn'],director='',country='',amount=35649923149)
# Synthetic fixture based on public page labels; no real production access in tests.
H='<h3>Con Mắt Thứ Ba</h3><p>125 phút</p><div>Doanh số</div><h3>35,649,923,149₫</h3><div>Suất chiếu</div><h3>888,888</h3><h3>Details</h3><li>Release date: 04/12/2026</li><li>Director:</li><li>Country:</li>'
S=dict(film_id=F['film_id'],scope='VN',revenue_period='total',snapshot_id='bov162v1:test',revenue_vnd='35649923149',as_of='2026-12-11',captured_at=T.isoformat(),source_url=U)
E=dict(film_id=F['film_id'],source='CINEMATONE',source_url='https://cinematone.info/movies/profit/test.htm',status='verified',scope='VN',revenue_period='total',currency='VND',revenue_vnd='100000000',as_of='2026-12-10')
class Reliable(unittest.TestCase):
 def test_identity(self):self.assertEqual(r.identity(R,U,[F],{F['film_id']}),F)
 def test_identity_reject(self):
  for rec in [{**R,'title':'Con Mắt Thứ Ba 2'},{**R,'release_date_vn':'2026-12-05'},{**R,'country':'US'},{**R,'director':'Other'}]:self.assertIsNone(r.identity(rec,U,[F],{F['film_id']}))
  self.assertIsNone(r.identity(R,U,[F,{**F,'film_id':'duplicate'}],{F['film_id']}));self.assertIsNone(r.identity(R,U,[F],{'other'}))
 def test_curated_me_min(self):
  f={**F,'title':'Mẹ Mìn','original_title':'Mẹ Mìn','director':'Jack Carry On','release_date_vn':'2026-12-02'};rec={**R,'title':'Mẹ Mìn: Giao Kèo Với Quỷ','release_date_vn':'2026-11-27'}
  self.assertEqual(r.identity(rec,p.ME_URL,[f],{f['film_id']}),f);self.assertIsNone(r.identity({**rec,'release_date_vn':'2026-11-26'},p.ME_URL,[f],{f['film_id']}))
 def test_detail(self):self.assertEqual(r.legacy_amount(H,R,U),R['amount'])
 def test_hidden_ignored(self):self.assertEqual(r.legacy_amount(H+'<div hidden>Doanh số: 1đ</div>',R,U),R['amount'])
 def test_wrong_period(self):
  for v in [H.replace('Doanh số','Doanh thu cuối tuần'),H+'<p>Doanh thu hôm nay</p>',H+'<input type="date">',H+'<p>Doanh số: 1000đ</p>',H.replace('Con Mắt Thứ Ba','Phim khác'),H.replace('35,649,923,149₫','888,888₫')]:self.assertIsNone(r.legacy_amount(v,R,U))
 def test_url(self):
  for u in [U+'?period=day','https://evil.test/movie/con-mat-thu-ba/',U+'#x']:self.assertIsNone(r.legacy_amount(H,R,u))
 def test_retry_old_parser_only(self):
  self.assertTrue(r.recheck_old_parser(U,{'result':'legacy_total_or_identity_unconfirmed'}))
  for x in ['legacy_total_or_identity_unconfirmed_162','blocked','HTTP 404','source_unavailable','ok']:self.assertFalse(r.recheck_old_parser(U,{'result':x}))
  self.assertFalse(r.recheck_old_parser('https://v1.boxofficevietnam.com/',{'result':'legacy_total_or_identity_unconfirmed'}))
 def test_consent(self):
  with patch.dict(os.environ,{'BOV_LEGACY_TOTAL_V162_ALLOWED':'false','BOV_LEGACY_DETAIL_TOTAL_ALLOWED':'true'}):self.assertFalse(r.generic_allowed(F,U,[F]))
  with patch.dict(os.environ,{'BOV_LEGACY_TOTAL_V162_ALLOWED':'true'}):self.assertTrue(r.generic_allowed(F,U,[F]))
 def test_fallback(self):
  with patch.dict(os.environ,{'CINEMATONE_ALLOWED':'true'}):
   self.assertEqual(len(r.fallback_candidates([F],[],[E],T)),1);self.assertEqual(r.fallback_candidates([F],[S],[E],T),[])
   for e in [{**E,'currency':'USD'},{**E,'status':'review'},{**E,'scope':'WORLD'},{**E,'revenue_period':'daily'},{**E,'as_of':'2026-12-12'},{**E,'as_of':'2026-12-01'},{**E,'source_url':'https://bad.example/a'}]:self.assertEqual(r.fallback_candidates([F],[],[e],T),[])
  with patch.dict(os.environ,{'CINEMATONE_ALLOWED':'false'}):self.assertEqual(r.fallback_candidates([F],[],[E],T),[])
 def test_health(self):
  self.assertEqual(r.health_status([{'status':'failed','message':'eligible=16'}],[]),'no_new_degraded');self.assertEqual(r.health_status([{'status':'success','message':'verified=1; duplicate_slot_amount=1'}],[]),'no_change');self.assertEqual(r.health_status([{'status':'success'}],[S]),'success');self.assertEqual(r.health_status([{'status':'partial'}],[S]),'partial');self.assertEqual(r.health_status([{'status':'skipped'}],[]),'no_new')
 def test_public(self):
  check=dict(source='LIVE_HEALTH_162',finished_at=T.isoformat(),status='no_new_degraded',rows_written='0');h=r.public_health([F],[S,{**S,'snapshot_id':'manual:x','captured_at':(T+timedelta(minutes=1)).isoformat()}],[check],T+timedelta(minutes=2));self.assertEqual(h['last_observation'],S['captured_at']);self.assertEqual(h['status'],'no_new_degraded');self.assertEqual(h['new_snapshots'],0)
  self.assertEqual(r.public_health([F],[{**S,'snapshot_id':'manual:x'}],[],T)['last_observation'],'')
 def test_output(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'output';summary=Path(d)/'summary'
   with patch.dict(os.environ,{'GITHUB_OUTPUT':str(path),'GITHUB_STEP_SUMMARY':str(summary)}):self.assertEqual(r.workflow_report([{'status':'failed'}],[]),'no_new_degraded')
   self.assertIn('live_health=no_new_degraded',path.read_text());self.assertIn('New snapshots: **0**',summary.read_text())
 def test_live_due_new_prefix(self):
  self.assertFalse(p.priority_due(F,[S],{},T,lambda *a:True));self.assertTrue(p.priority_due(F,[S],{},T+timedelta(hours=6),lambda *a:False))
if __name__=='__main__':unittest.main()
