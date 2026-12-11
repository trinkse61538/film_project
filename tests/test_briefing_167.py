import unittest
from datetime import datetime, timezone, timedelta
from daily_briefing import report, run, due, STATE
T=datetime(2026,12,11,1,5,tzinfo=timezone.utc)
URL='https://v1.boxofficevietnam.com/movie/a/'
F=dict(film_id='f',title='Phim A',country='VN',release_date_vn='2026-12-09',source_url='https://www.themoviedb.org/movie/1')
R=dict(film_id='f',as_of='2026-12-11',captured_at='2026-12-11T01:00:00+00:00',revenue_vnd='3000000000',scope='VN',revenue_period='total',source_url=URL)
P=dict(R,as_of='2026-12-10',captured_at='2026-12-10T01:00:00+00:00',revenue_vnd='1000000000')
class Fake:
 def __init__(self):self.data={'FILMS':[F],'BOX_OFFICE':[P,R],'CRAWL_LOG':[]};self.calls=0;self.response=Response();self.fail=False
 def read(self,b,s):return self.data.get(s,[])
 def write(self,b,s,rs):
  rows=self.data.setdefault(s,[])
  for r in rs:
   old=next((x for x in rows if x['state_id']==r['state_id']),None)
   if old is not None:old.update(r)
   else:rows.append(dict(r))
 def post(self,u,**kwargs):
  self.calls+=1;assert kwargs['json']['chat_id']=='123';assert len(kwargs['json']['text'])<4096;assert kwargs['allow_redirects'] is False
  if self.fail:raise TimeoutError()
  return self.response
 def run(self,now=T,manual=False,owner='123',token='123:abc'):
  return run(self,self.read,self.write,lambda *args:[{'urgent':True}],self.post,token,owner,now,manual)
class Response:
 def __init__(self,status=200,data=None):self.status_code=status;self.ok=status==200;self.data=data if data is not None else {'ok':True}
 def json(self):return self.data
class BriefTests(unittest.TestCase):
 def msg(self,rows=None,films=None,logs=()):return report([F] if films is None else films,[P,R] if rows is None else rows,logs,2,T)
 def test_report(self):
  m=self.msg();self.assertIn('3,00 tỷ',m);self.assertIn('+2,00 tỷ',m);self.assertIn('Không phải doanh thu riêng hôm nay',m);self.assertIn('2 mục gần ngày chiếu',m)
 def test_latest_only(self):self.assertIn('Tổng tích lũy theo mốc gần nhất: 3,00 tỷ',self.msg([P,P,R,R]))
 def test_wrong_period_scope(self):self.assertIn('Chưa có dữ liệu',self.msg([dict(R,revenue_period='day'),dict(R,scope='world')]))
 def test_future_capture(self):self.assertIn('Chưa có dữ liệu',self.msg([dict(R,captured_at='2026-12-11T01:10:00+00:00')]))
 def test_presales(self):self.assertIn('Chưa có dữ liệu',self.msg([dict(P,as_of='2026-12-08')]))
 def test_cross_source(self):self.assertIn('Chưa đủ cặp mốc',self.msg([dict(P,source_url='https://example.com/film'),R]))
 def test_decrease(self):self.assertIn('Chưa đủ cặp mốc',self.msg([dict(P,revenue_vnd='4000000000'),R]))
 def test_gap(self):self.assertIn('Chưa đủ cặp mốc',self.msg([dict(P,as_of='2026-12-09'),R]))
 def test_stale(self):self.assertIn('Cũ hơn: 1',self.msg([dict(P,as_of='2026-12-09')]))
 def test_upcoming(self):self.assertIn('15/12 — Phim B',self.msg(films=[F,dict(F,film_id='b',title='Phim B',release_date_vn='2026-12-15')]))
 def test_foreign(self):self.assertIn('0 phim | 0',self.msg(films=[dict(F,country='US')]))
 def test_tie_conflict(self):self.assertIn('xung đột, chưa tính',self.msg([R,dict(R,revenue_vnd='4')]))
 def test_health(self):self.assertIn('Nguồn tạm nghỉ',self.msg(logs=[dict(source='LIVE_HEALTH_162',finished_at='2026-12-11T00:30:00+00:00',status='cooldown')]))
 def test_window(self):self.assertTrue(due(T));self.assertFalse(due(T-timedelta(hours=1)));self.assertFalse(due(T+timedelta(hours=4)));self.assertTrue(due(T+timedelta(hours=4),True))
 def test_send_once(self):
  b=Fake();self.assertEqual(b.run(),'sent');self.assertEqual(b.run(),'already_sent');self.assertEqual(b.calls,1);self.assertEqual(b.run(T+timedelta(days=1)),'sent')
 def test_outside(self):
  b=Fake();self.assertEqual(b.run(T+timedelta(hours=4)),'outside_window');self.assertEqual(b.calls,0);self.assertEqual(b.run(T+timedelta(hours=4),True),'sent')
 def test_config(self):
  b=Fake();self.assertEqual(b.run(owner='-100'),'missing_config');self.assertEqual(b.run(token='bad'),'missing_config');self.assertEqual(b.calls,0)
 def test_ambiguous(self):
  b=Fake();b.fail=True;self.assertEqual(b.run(),'uncertain');self.assertEqual(b.run(),'already_uncertain');self.assertEqual(b.calls,1)
 def test_claim(self):
  b=Fake();b.data['REVENUE_DISCOVERY_STATE']=[dict(state_id=STATE+'2026-12-11',result='sending')];self.assertEqual(b.run(),'already_sending');self.assertEqual(b.calls,0)
 def test_retry(self):
  b=Fake();b.response=Response(429,{'ok':False,'error_code':429,'parameters':{'retry_after':120}});self.assertEqual(b.run(),'retry');self.assertEqual(b.run(T+timedelta(seconds=60)),'retry_later');b.response=Response();self.assertEqual(b.run(T+timedelta(seconds=121)),'sent')
 def test_5xx(self):
  b=Fake();b.response=Response(502,{'ok':False});self.assertEqual(b.run(),'uncertain')
if __name__=='__main__':unittest.main()
