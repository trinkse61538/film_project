import unittest
from datetime import datetime,timedelta,timezone
from revenue_lifecycle import classify,live_due,stage_controls,locked,report,historical_eligible,latest_by_id
T=datetime(2026,12,10,1,0,tzinfo=timezone.utc)
def film(a=100,**kw):return dict(film_id='f',title='Phim',country='VN',release_year='2026',release_date_vn=(T.date()-timedelta(days=a)).isoformat(),**kw)
def rev(**kw):return {**dict(film_id='f',snapshot_id='bov149:x',as_of='2026-12-09',captured_at='2026-12-09T01:00:00+00:00',scope='VN',revenue_period='total',source_url='https://boxofficevietnam.com/movie/test',revenue_vnd='1000000'),**kw}
def approved(f,r):return dict(film_id='f',decision='approved_final',release_date_vn=f['release_date_vn'],snapshot_id=r['snapshot_id'],final_evidence_url='https://example.org/final')
class Lifecycle(unittest.TestCase):
 def test_bands(self):
  for a,s in [(-15,'upcoming'),(-14,'presale_candidate'),(-1,'presale_candidate'),(0,'live_candidate'),(60,'live_candidate'),(61,'cooling'),(90,'cooling'),(91,'historical_missing')]:self.assertEqual(classify(film(a),None,{},T),s)
 def test_age_not_final(self):self.assertEqual(classify(film(900),rev(),{},T),'historical_covered')
 def test_final_bound_to_snapshot(self):
  f=film();r=rev();c=approved(f,r);self.assertTrue(locked(f,r,c,T));self.assertFalse(locked(f,rev(snapshot_id='new'),c,T));self.assertFalse(locked(film(50),r,c,T));self.assertFalse(locked(f,r,{**c,'final_evidence_url':''},T))
 def test_legacy_not_verified(self):
  f=film();r=rev(snapshot_id='bov131:x',source_url='https://v1.boxofficevietnam.com/movie/test/');self.assertFalse(locked(f,r,approved(f,r),T));self.assertTrue(historical_eligible(f,r,{},T))
 def test_watch_reopens(self):self.assertEqual(classify(film(),rev(),{'decision':'watch'},T),'live_watch')
 def test_stage_idempotent(self):
  f=film();r=rev();out=stage_controls([f],[r],[],T);self.assertEqual(out[0]['decision'],'pending');self.assertEqual(stage_controls([f],[r],out,T),[])
 def test_due_slots(self):
  f=film(5);r=rev(captured_at=T.isoformat());self.assertFalse(live_due(f,[r],{},T));self.assertTrue(live_due(f,[r],{},T+timedelta(hours=12)));self.assertFalse(live_due(film(70),[r],{},T+timedelta(hours=12)))
 def test_daily_does_not_count(self):self.assertTrue(live_due(film(5),[rev(captured_at=T.isoformat(),revenue_period='daily')],{},T))
 def test_foreign_and_unknown(self):
  self.assertEqual(classify({**film(),'country':'US'},None,{},T),'out_of_scope');self.assertEqual(classify({**film(),'release_date_vn':''},None,{},T),'unknown_date_missing')
 def test_historical_targeting(self):
  self.assertTrue(historical_eligible(film(),None,{},T));self.assertFalse(historical_eligible(film(),rev(),{},T));self.assertFalse(historical_eligible(film(1),None,{},T))
 def test_report_and_watchdog(self):
  f=film();r=rev();t=T+timedelta(hours=3);x=report([f,f],[r,rev(revenue_period='daily')],[dict(film_id='f',runtime_minutes='100',vn_release_type='theatrical')],[],[],t);self.assertEqual(x['sample']['count'],1);self.assertEqual(x['years'][0]['theatrical_covered'],1);self.assertEqual(x['watchdog']['status'],'overdue')
  x=report([f],[r],[],[],[dict(source='LIFECYCLE_LIVE_150',message='slot=2026-12-10 07:17; scheduled attempt',status='partial',finished_at=T.isoformat())],t);self.assertEqual(x['watchdog']['status'],'partial')
 def test_no_private_notes(self):
  f=film();r=rev();x=report([f],[r],[],[{**approved(f,r),'notes':'PRIVATE'}],[],T);self.assertNotIn('PRIVATE',str(x))
 def test_latest_only_and_missing_not_zero(self):
  x=report([film(),{**film(),'film_id':'g'}],[rev(),rev(snapshot_id='b',as_of='2026-12-10',revenue_vnd='2000000')],[],[],[],T);self.assertEqual(x['sample']['mean_vnd'],2000000);self.assertEqual(x['sample']['count'],1)

 def test_bov_smart_watch_and_duplicate(self):
  from unittest.mock import patch,Mock
  from bov_live import run
  from schema import SCHEMA
  from test_bov_live_149 import F,U,HTML,T as live_t
  data={'FILMS':[F]}
  def read(b,n):return [x.copy() for x in data.get(n,[])]
  def up(b,n,rows):
   k=SCHEMA[n][0];existing={x[k]:x for x in data.get(n,[])}
   for r in rows:existing.setdefault(r[k],{}).update(r)
   data[n]=list(existing.values());return len(rows)
  get=Mock(return_value=HTML)
  with patch('bov_live.read_rows',read),patch('bov_live.upsert',up),patch.dict('os.environ',{'BOV_ALLOWED':'false','BOV_NEW_ALLOWED':'false'}):
   self.assertEqual(len(run(None,live_t,new_fetch=get,smart=True)[0]),1)
   self.assertEqual(run(None,live_t+timedelta(minutes=10),new_fetch=get,smart=True)[0],[])
   self.assertEqual(get.call_count,1)
   data['FILMS']=[{**F,'release_date_vn':'2019-01-01'}];data['REVENUE_LIFECYCLE']=[dict(film_id=F['film_id'],decision='watch')]
   self.assertEqual(len(run(None,live_t+timedelta(days=1),new_fetch=get,smart=True)[0]),1)
   self.assertEqual(get.call_count,2)
 def test_smart_history_skips_covered_page(self):
  from unittest.mock import patch,Mock
  from revenue import run,BOV,ARCHIVE
  from test_revenue import U,F,HTML
  from schema import SCHEMA
  f={**F,'release_date_vn':'2021-12-01','release_year':'2021'}
  r=rev(film_id=f['film_id'],snapshot_id='bov149hist:x',source_url=U,as_of='2021-12-31')
  data={'FILMS':[f],'BOX_OFFICE':[r],'BOX_OFFICE_MAPPING':[dict(mapping_id='x',film_id=f['film_id'],source_url=U,status='verified')]}
  def read(b,n):return [x.copy() for x in data.get(n,[])]
  def up(b,n,rows):
   k=SCHEMA[n][0];existing={x[k]:x for x in data.get(n,[])}
   for r in rows:existing.setdefault(r[k],{}).update(r)
   data[n]=list(existing.values());return len(rows)
  get=Mock(side_effect=lambda u:'<a href="'+U+'">Movie</a>' if u in (BOV,ARCHIVE) else (_ for _ in ()).throw(__import__('revenue').SourceError('HTTP 404')))
  with patch('revenue.read_rows',read),patch('revenue.upsert',up),patch('revenue.insert_reviews'):
   run(None,historical=True,fetch=get,t=T,year_range=(2013,2026),strict_total=True,smart=True)
  self.assertNotIn(U,[call.args[0] for call in get.call_args_list]);self.assertEqual(len(data['BOX_OFFICE']),1)
