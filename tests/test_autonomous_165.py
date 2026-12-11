import unittest, os
from datetime import date,datetime,timezone
from unittest.mock import patch,Mock
import autonomous as a
D=date(2026,12,11);T=datetime(2026,12,11,7,tzinfo=timezone.utc)
F=dict(film_id='f',title='Film',original_title='Film',country='VN',release_date_vn='2026-12-02',release_year='2026')
E=dict(evidence_id='e',film_id='f',title='Film',release_date_vn='2026-12-02',release_year='2026',as_of='2026-12-10',revenue_vnd='1000000000',currency='VND',scope='VN',revenue_period='total',source='DOANHTHUPHIM',source_url='https://doanhthuphim.vn/a',status='verified',method='dated domestic cumulative report; publisher=Studio')
I=dict(import_id='i',kind='revenue',film_id='f',title='Film',as_of=E['as_of'],value=E['revenue_vnd'],scope='VN',revenue_period='total',source_url=E['source_url'],approval='pending',result='review: proof')
R=dict(snapshot_id='auto165:x',film_id='f',as_of=E['as_of'],revenue_vnd=E['revenue_vnd'],scope='VN',revenue_period='total',source_url=E['source_url'])
def norm(s):return s.lower().strip()
class Book:
    url='https://docs.google.com/spreadsheets/d/test/edit'
class Auto(unittest.TestCase):
 def setUp(self):
    self.env=patch.dict(os.environ,{'DOANHTHUPHIM_ALLOWED':'true','PRESS_REVENUE_ALLOWED':'true','FILMOS_AUTO_APPROVAL_ALLOWED':'true','FILMOS_PUBLIC_REVIEW_COUNT_ALLOWED':'false','FILMOS_REVIEW_TELEGRAM_ALLOWED':'false','GITHUB_STEP_SUMMARY':''},clear=True);self.env.start();self.addCleanup(self.env.stop)
 def plan(self,e=None,h=None,i=None,f=None):return a.plan([F if f is None else f],h or [],[E] if e is None else e,i or [],D,norm)
 def test_verified(self):self.assertEqual(len(self.plan()[0]),1)
 def test_scope(self):self.assertFalse(self.plan([{**E,'scope':'world'}])[0])
 def test_period(self):self.assertFalse(self.plan([{**E,'revenue_period':'daily'}])[0])
 def test_currency(self):self.assertFalse(self.plan([{**E,'currency':'USD'}])[0])
 def test_identity(self):self.assertFalse(self.plan([{**E,'title':'Another'}])[0])
 def test_date_conflict(self):self.assertFalse(self.plan([{**E,'release_date_vn':'2026-12-01'}])[0])
 def test_future(self):self.assertFalse(self.plan([{**E,'as_of':'2026-12-12'}])[0])
 def test_presale(self):self.assertFalse(self.plan([{**E,'as_of':'2026-12-01'}])[0])
 def test_old(self):self.assertFalse(self.plan([{**E,'as_of':'2026-12-03'}])[0])
 def test_no_permission(self):
    with patch.dict(os.environ,{'DOANHTHUPHIM_ALLOWED':'false'}):self.assertFalse(self.plan()[0])
 def test_press_requires_approval(self):
    e={**E,'source':'PRESS','source_url':'https://thanhnien.vn/a','method':'rounded domestic gross reported on publication date; not audited final'}
    self.assertFalse(self.plan([e])[0]);self.assertTrue(self.plan([{**e,'status':'approved'}])[0])
 def test_publisher_required(self):self.assertFalse(self.plan([{**E,'method':'dated domestic cumulative report; publisher='}])[0])
 def test_host(self):self.assertFalse(self.plan([{**E,'source_url':'https://doanhthuphim.vn.evil.example/a'}])[0])
 def test_duplicate(self):self.assertFalse(self.plan(h=[R])[0])
 def test_newer(self):self.assertFalse(self.plan(h=[{**R,'as_of':'2026-12-11'}])[0])
 def test_decrease(self):self.assertEqual(len(self.plan(h=[{**R,'as_of':'2026-12-09','revenue_vnd':'2000000000'}])[1]),1)
 def test_conflict(self):self.assertEqual(len(self.plan([E,{**E,'evidence_id':'other','revenue_vnd':'2000000000'}])[1]),1)
 def test_rejected(self):self.assertFalse(self.plan(i=[{**I,'approval':'rejected'}])[0])
 def test_pending_conflict(self):self.assertEqual(len(self.plan(i=[{**I,'value':'2000000000'}])[1]),1)
 def fake(self):
    data={'FILMS':[F.copy()],'BOX_OFFICE':[],'REVENUE_EVIDENCE':[E.copy()],'SOURCE_IMPORT':[I.copy()],'REVIEW_QUEUE':[],'FILM_DISCOVERY':[],'REVENUE_DISCOVERY_STATE':[]}
    keys={'BOX_OFFICE':'snapshot_id','SOURCE_IMPORT':'import_id','REVIEW_QUEUE':'review_id','REVENUE_DISCOVERY_STATE':'state_id','BOX_OFFICE_LATEST':'film_id'}
    def read(b,s):return [x.copy() for x in data.get(s,[])]
    def write(b,s,rows):
      k=keys[s];old={x[k]:x for x in data.get(s,[])}
      for r in rows:old[r[k]]={**old.get(r[k],{}),**r}
      data[s]=list(old.values())
    return data,read,write
 def test_run_idempotent(self):
    data,read,write=self.fake();run=lambda:a.run(Book(),read,write,norm,lambda b:(0,''),lambda x:x,T)
    r=run();self.assertEqual((r['auto_added'],r['duplicate_closed'],r['urgent']),(1,1,0));self.assertEqual(data['SOURCE_IMPORT'][0]['result'],'applied');self.assertEqual(run()['auto_added'],0);self.assertEqual(len(data['BOX_OFFICE']),1)
 def test_off_no_write(self):
    data,read,write=self.fake()
    with patch.dict(os.environ,{'FILMOS_AUTO_APPROVAL_ALLOWED':'false'}):r=a.run(Book(),read,write,norm,Mock(side_effect=AssertionError),lambda x:x,T)
    self.assertEqual(r['urgent'],1);self.assertFalse(data['BOX_OFFICE']);self.assertEqual(data['SOURCE_IMPORT'][0]['approval'],'pending')
 def test_public_private(self):
    _,read,_=self.fake();self.assertIsNone(a.public_counts(Book(),read,T))
    with patch.dict(os.environ,{'FILMOS_PUBLIC_REVIEW_COUNT_ALLOWED':'true'}):self.assertEqual(a.public_counts(Book(),read,T),{'urgent':1,'total':1})
 def test_telegram_dedupe(self):
    _,read,write=self.fake();post=Mock();post.return_value.ok=True;post.return_value.json.return_value={'ok':True};items=a.review_items([F],[I],[],[],D)
    with patch.dict(os.environ,{'FILMOS_REVIEW_TELEGRAM_ALLOWED':'true','FILMOS_TELEGRAM_BOT_TOKEN':'123:abc','FILMOS_TELEGRAM_CHAT_ID':'123'}):
      self.assertEqual(a.notify(Book(),items,D,read,write,post),'sent');self.assertEqual(a.notify(Book(),items,D,read,write,post),'already_notified');self.assertEqual(post.call_count,1)
 def test_telegram_failure(self):
    _,read,write=self.fake();post=Mock(side_effect=RuntimeError('secret'));items=a.review_items([F],[I],[],[],D)
    with patch.dict(os.environ,{'FILMOS_REVIEW_TELEGRAM_ALLOWED':'true','FILMOS_TELEGRAM_BOT_TOKEN':'123:abc','FILMOS_TELEGRAM_CHAT_ID':'123'}):self.assertEqual(a.notify(Book(),items,D,read,write,post),'delivery_failed')
 def test_decrease_review(self):
    data,read,write=self.fake();a.stage_decrease(Book(),F,E['source_url'],E['as_of'],20,10,read,write);a.stage_decrease(Book(),F,E['source_url'],E['as_of'],20,10,read,write);self.assertEqual(len(data['REVIEW_QUEUE']),1)
if __name__=='__main__':unittest.main()
