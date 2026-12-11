import unittest
from datetime import date,datetime,timezone
from unittest.mock import patch
import telegram_control as t
F={'film_id':'f','title':'Film','release_year':'2026','release_date_vn':'2026-12-01','country':'VN'}
R={'import_id':'x','film_id':'f','title':'Film','release_year':'2026','kind':'revenue','value':'1000','as_of':'2026-12-10','scope':'VN','revenue_period':'total','source_url':'https://v1.boxofficevietnam.com/movie/film/','approval':'pending','result':'review: test'}
D=date(2026,12,11)
class Test(unittest.TestCase):
 def setUp(self):
  self.db={'FILMS':[F.copy()],'SOURCE_IMPORT':[R.copy()],'BOX_OFFICE':[],'BOX_OFFICE_LATEST':[],'REVENUE_DISCOVERY_STATE':[]};self.env=patch.dict('os.environ',{'BOV_ALLOWED':'true'});self.env.start();self.addCleanup(self.env.stop)
 def read(self,b,k):return [r.copy() for r in self.db.get(k,[])]
 def write(self,b,k,rows):
  key={'SOURCE_IMPORT':'import_id','BOX_OFFICE':'snapshot_id','BOX_OFFICE_LATEST':'film_id','REVENUE_DISCOVERY_STATE':'state_id'}[k]
  for r in rows:
   old=next((x for x in self.db[k] if x[key]==r[key]),None)
   if old is None:self.db[k].append(r.copy())
   else:old.update(r)
 def importer(self,r,f):return 'BOX_OFFICE',{'snapshot_id':'import:x','film_id':'f','as_of':r['as_of'],'revenue_vnd':r['value'],'scope':'VN','revenue_period':'total','source_url':r['source_url']}
 def decide(self,action='approve',fp=None):return t.decide(None,fp or t.fingerprint(R),action,self.read,self.write,self.importer,lambda x:x,D)
 def test_approve(self):
  self.assertTrue(self.decide()[1]);self.assertEqual(self.db['SOURCE_IMPORT'][0]['result'],'applied');self.assertEqual(len(self.db['BOX_OFFICE']),1);self.assertFalse(self.decide()[1])
 def test_reject(self):
  self.assertTrue(self.decide('reject')[1]);self.assertEqual(self.db['SOURCE_IMPORT'][0]['approval'],'rejected');self.assertFalse(self.db['BOX_OFFICE'])
 def test_stale(self):
  self.db['SOURCE_IMPORT'][0]['value']='2000';self.assertFalse(self.decide()[1])
 def test_conflict(self):
  self.db['BOX_OFFICE']=[{**self.importer(R,[])[1],'revenue_vnd':'2000'}];self.assertFalse(self.decide()[1])
 def test_future(self):self.assertFalse(t.valid({**R,'as_of':'2027-01-01'},[F],D))
 def test_scope(self):self.assertFalse(t.valid({**R,'scope':'world'},[F],D))
 def test_wrong_period(self):self.assertFalse(t.valid({**R,'revenue_period':'daily'},[F],D))
 def test_unknown_host(self):self.assertFalse(t.valid({**R,'source_url':'https://evil.test/'},[F],D))
 def test_permission(self):
  with patch.dict('os.environ',{'BOV_ALLOWED':'false'}):self.assertFalse(t.valid(R,[F],D))
 def test_owner(self):
  u={'message':{'chat':{'type':'private','id':12},'from':{'id':12}}};self.assertTrue(t.authorized(u,'12'));self.assertFalse(t.authorized(u,'13'));u['message']['chat']['type']='group';self.assertFalse(t.authorized(u,'12'))
 def test_callback_owner(self):
  u={'callback_query':{'message':{'chat':{'type':'private','id':12}},'from':{'id':13}}};self.assertFalse(t.authorized(u,'12'))
 def test_fingerprint(self):self.assertNotEqual(t.fingerprint(R),t.fingerprint({**R,'value':'2000'}))
 def test_report(self):self.assertIn('Không phải doanh thu riêng hôm nay',t.report(None,'/today',self.read,D))
 def test_poll(self):
  sent=[]
  def api(m,p):
   if m=='getUpdates':return [{'update_id':1,'message':{'chat':{'type':'private','id':12},'from':{'id':12},'text':'/pending'}},{'update_id':2,'message':{'chat':{'type':'private','id':99},'from':{'id':99},'text':'/pending'}}]
   sent.append((m,p));return True
  self.assertFalse(t.run(None,self.read,self.write,self.importer,lambda x:x,api,'12',datetime(2026,12,11,tzinfo=timezone.utc)));self.assertEqual(len(sent),2);self.assertEqual(self.db['REVENUE_DISCOVERY_STATE'][0]['offset'],'3');self.assertIn('a:',sent[1][1]['reply_markup']['inline_keyboard'][0][0]['callback_data'])
if __name__=='__main__':unittest.main()
