import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch,Mock
from bov_live import NEW,parse_new,explicit_total,new_url,candidates,run,NewFetcher,trusted_new
from revenue import Blocked, BOV
from export_json import freshness,revenue_verification
from schema import SCHEMA
T=datetime(2026,12,10,1,38,tzinfo=timezone.utc)
F=dict(film_id='tmdb:1830881',title='Phi Vụ Bông Tuyết Vàng',original_title='Phi Vụ Bông Tuyết Vàng',release_year='2026',release_date_vn='2026-12-11',country='VN',director='Dương Khắc Linh')
U=NEW+'movie/phi-vu-bong-tuyet-vang';V=BOV+'movie/phi-vu-bong-tuyet-vang/'
# Synthetic fixture derived from user screenshot, not actual downloaded source HTML.
HTML='<main><h1>Phi Vụ Bông Tuyết Vàng</h1><div><span>2026</span> | <span>85 phút</span> | <span>VN</span></div><div>TỔNG DOANH THU</div><div>141.014.000 <span>đ</span></div><div>ĐẠO DIỄN</div><div>Dương Khắc Linh</div><aside><div>Doanh thu hôm nay</div><div>6.516.000đ</div></aside></main>'
OLD='<h1>Doanh số phòng vé phim Phi Vụ Bông Tuyết Vàng</h1><li>11/12/2026 (Việt Nam)</li><li>Director: Dương Khắc Linh</li><div>Tổng doanh thu</div><h3>25.568.000đ</h3>'
class Tests(unittest.TestCase):
 def setUp(self):
  self.env=patch.dict('os.environ',{'BOV_NEW_ALLOWED':'false','BOV_ALLOWED':'false'});self.env.start();self.addCleanup(self.env.stop)
  self.data={'FILMS':[F.copy()]}
  self.patches=[patch('bov_live.read_rows',lambda b,n:[r.copy() for r in self.data.get(n,[])]),patch('bov_live.upsert',self.up)]
  for p in self.patches:p.start();self.addCleanup(p.stop)
 def up(self,b,n,rows):
  tab=self.data.setdefault(n,[]);k=SCHEMA[n][0];by={r[k]:r for r in tab}
  for r in rows:by.setdefault(r[k],{}).update(r)
  self.data[n]=list(by.values());return len(rows)
 def test_lifetime_not_daily(self):self.assertEqual(parse_new(HTML,U,[F])[0][1],141014000)
 def test_plain_daily_or_generic_rejected(self):
  for label in ['Doanh số','Doanh thu hôm nay','Doanh thu ngày','Doanh thu cuối tuần']:
   self.assertIsNone(explicit_total(HTML.replace('TỔNG DOANH THU',label)))
 def test_conflicts_and_hidden(self):
  self.assertIsNone(explicit_total(HTML+'<p>Tổng doanh thu: 999.000đ</p>'))
  self.assertEqual(explicit_total(HTML+'<div hidden><p>Tổng doanh thu: 999.000đ</p></div>'),141014000)
 def test_wrong_film_year_country_director(self):
  for h in [HTML.replace('2026','2025'),HTML.replace('>VN<','>US<'),HTML.replace('Dương Khắc Linh','Khác'),HTML.replace('Phi Vụ Bông Tuyết Vàng','Phim khác'),'<p>Đang tải...</p>']:
   self.assertIsNone(parse_new(h,U,[F])[0])
  self.assertIsNone(parse_new(HTML,NEW+'movie/other',[F])[0])
 def test_ambiguous_and_url(self):
  self.assertIsNone(parse_new(HTML,U,[F,{**F,'film_id':'x'}])[0]);self.assertEqual(new_url(V),U)
  for u in [NEW+'?a=1','https://other.com/movie/abc',U+'?day=today',NEW+'movie/../abc']:
   self.assertEqual(new_url(u),'')
 def test_candidates_pre_release_and_history(self):
  self.assertEqual(candidates([F],[],[],T),[(F['film_id'],U)])
  self.assertEqual(candidates([{**F,'release_date_vn':'2019-01-01'}],[],[],T),[])
 def test_two_slots_and_changed_same_slot(self):
  x,_=run(None,T,new_fetch=lambda u:HTML);self.assertEqual(x[0]['revenue_vnd'],'141014000');self.assertTrue(trusted_new(x[0]))
  self.assertEqual(run(None,T+timedelta(minutes=5),new_fetch=lambda u:HTML)[0],[])
  x,_=run(None,T+timedelta(minutes=10),new_fetch=lambda u:HTML.replace('141.014.000','142.014.000'));self.assertEqual(len(x),1)
  x,_=run(None,T+timedelta(hours=12),new_fetch=lambda u:HTML.replace('141.014.000','142.014.000'));self.assertEqual(len(x),1)
  self.assertEqual(len(self.data['BOX_OFFICE']),3);self.assertEqual(len(self.data['BOX_OFFICE_LATEST']),1)
 def test_no_generic_fallback(self):
  out,logs=run(None,T,new_fetch=lambda u:'<p>Đang tải...</p>',old_fetch=lambda u:OLD.replace('Tổng doanh thu','Doanh số'));self.assertEqual(out,[]);self.assertIn('legacy_total_or_identity_unconfirmed',logs[1]['message'])
 def test_strict_fallback_and_not_supersede_new(self):
  out,_=run(None,T,new_fetch=lambda u:'<p>Đang tải...</p>',old_fetch=lambda u:OLD);self.assertEqual(out[0]['revenue_vnd'],'25568000');self.assertTrue(out[0]['snapshot_id'].startswith('bov149v1:'))
  t=T+timedelta(hours=13);run(None,t,new_fetch=lambda u:HTML);out,_=run(None,t+timedelta(hours=12),old_fetch=lambda u:OLD);self.assertEqual(out,[]);self.assertEqual(self.data['BOX_OFFICE_LATEST'][0]['revenue_vnd'],'141014000')
 def test_decrease_review(self):
  run(None,T,new_fetch=lambda u:HTML);out,logs=run(None,T+timedelta(hours=12),new_fetch=lambda u:HTML.replace('141.014.000','25.568.000'));self.assertEqual(out,[]);self.assertIn('decrease_review=1',logs[0]['message'])
 def test_block_cooldown(self):
  get=Mock(side_effect=Blocked('HTTP 403'));run(None,T,new_fetch=get);run(None,T+timedelta(minutes=10),new_fetch=get);self.assertEqual(get.call_count,1)
 def test_robots_fail_closed(self):
  with patch('bov_live.requests.Session') as factory:
   factory.return_value.get.return_value=Mock(status_code=200,headers={'Content-Type':'text/html'},text='<html>Đang tải</html>')
   with self.assertRaises(Blocked):NewFetcher()
 def test_freshness_old_then_verified(self):
  old=dict(film_id=F['film_id'],snapshot_id='bov131:x',source_url=V,captured_at=(T-timedelta(days=1)).isoformat(),revenue_vnd='25568000',scope='VN',revenue_period='total',as_of='2026-12-09')
  self.assertIn('cần xác minh kỳ',revenue_verification(old));self.assertEqual(freshness([F],[old],[old],[],T)['needs_attention'],1)
  out,logs=run(None,T,new_fetch=lambda u:HTML);x=freshness([F],out,[old]+out,logs,T);self.assertEqual(x['fresh_verified'],1);self.assertEqual(x['sources'][0]['last_snapshot'],T.isoformat())
 def test_permission_off(self):
  out,logs=run(None,T);self.assertEqual(out,[]);self.assertTrue(all(r['status']=='skipped' for r in logs))

 def test_historical_strict_cli_path(self):
  from revenue import run as legacy_run,ARCHIVE
  from test_revenue import F as film,U as u,HTML as body,ARCH as archive
  self.data={'FILMS':[film.copy()]}
  def fetch(url):
   if url==BOV:return f'<a href="{u}">Film</a>'
   if url==ARCHIVE:return archive
   if url==ARCHIVE+'page/2/':return f'<a href="{u}">Film</a>'
   if url==u:return body
   raise AssertionError(url)
  with patch('revenue.read_rows',lambda b,n:[r.copy() for r in self.data.get(n,[])]),patch('revenue.upsert',self.up),patch('revenue.insert_reviews'):
   n,_,_=legacy_run(None,True,fetch,T,strict_total=True);self.assertEqual(n,0)
  self.assertFalse(self.data.get('BOX_OFFICE'))
 def test_source_freshness_ignores_dashboard_export_time(self):
  self.assertEqual(freshness([F],[],[],[],T)['sources'][0]['last_snapshot'],'')
