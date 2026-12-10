import unittest, sys, types, tempfile
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
import historical_mining as h
F=dict(film_id='tmdb:1',title='Mất Xác',original_title='Mất Xác',country='VN',release_year='2014',release_date_vn='2014-08-22')
R=next(r for r in h.load_seed() if r['title']=='Mất xác')
TODAY='2026-12-10'
class HistoricalMining(unittest.TestCase):
 def stage(self,films=None,known=(),imports=(),seeds=None,start=2010,end=2026):
  return h.stage([F] if films is None else films,set(known),list(imports),[R] if seeds is None else seeds,start,end,TODAY)
 def test_seed_integrity(self):
  seeds=h.load_seed();self.assertEqual(len(seeds),50);self.assertEqual(len({(h.norm(r['title']),r['release_year']) for r in seeds}),50)
  for i,r in enumerate(seeds):
   f={**F,'film_id':str(i),'title':r['title'],'original_title':r['title'],'release_year':r['release_year'],'release_date_vn':''}
   self.assertEqual(len(self.stage([f],seeds=[r])[0]),1,r)
 def test_pending(self):
  p,s,_=self.stage();self.assertEqual(s['staged'],1);self.assertEqual(p[0]['approval'],'pending');self.assertEqual(p[0]['value'],'19000000000');self.assertEqual(p[0]['scope'],'VN');self.assertEqual(p[0]['revenue_period'],'total');self.assertIn('NOT confirmed final',p[0]['result'])
 def test_covered(self):self.assertEqual(self.stage(known=[F['film_id']])[1]['covered'],1)
 def test_prior_decisions(self):
  p=self.stage()[0][0]
  for a in ('pending','approved','rejected'):
   self.assertFalse(self.stage(imports=[{**p,'approval':a}])[0])
 def test_duplicate(self):self.assertEqual(len(self.stage(seeds=[R,R])[0]),1)
 def test_ambiguous_before_filter(self):self.assertEqual(self.stage([F,{**F,'film_id':'other'}],known=[F['film_id']])[1]['ambiguous'],1)
 def test_wrong_year(self):self.assertEqual(self.stage([{**F,'release_year':'2015'}])[1]['not_in_catalogue'],1)
 def test_wrong_country(self):self.assertEqual(self.stage([{**F,'country':'US'}])[1]['not_vn'],1)
 def test_date(self):self.assertEqual(self.stage([{**F,'release_date_vn':'2015-01-01'}])[1]['date_mismatch'],1)
 def test_invalid_amount_source_date(self):
  for change in ({'value':'0'},{'value':'1.5'},{'source_url':'https://tuoitre.vn.evil.example/a'},{'source_url':'https://evil@tuoitre.vn/a'},{'as_of':'2027-01-01'},{'basis':'weekly'}):
   self.assertFalse(self.stage(seeds=[{**R,**change}])[0])
 def test_year_filter(self):self.assertEqual(self.stage(start=2015)[1]['outside_range'],1)
 def test_missing_catalogue(self):self.assertEqual(self.stage([])[1]['not_in_catalogue'],1)
 def test_queue(self):
  q=h.research_queue([F],[],set(),[],2010,2026,TODAY);self.assertEqual(len(q),1);self.assertIn('https://www.google.com/search?',q[0]['archive']);self.assertFalse(h.research_queue([F],[{'film_id':F['film_id'],'runtime_minutes':'30'}],set(),[],2010,2026,TODAY))
 def test_run_mock(self):
  db={'FILMS':[F]}; writes=[]
  def put(b,n,rows):writes.append(n);db.setdefault(n,[]).extend(rows)
  store=types.SimpleNamespace(read_rows=lambda b,n:db.get(n,[]),upsert=put);rev=types.SimpleNamespace(latest_rows=lambda rows:rows)
  with patch.dict(sys.modules,{'store':store,'revenue':rev}):
   now=datetime(2026,12,10,tzinfo=timezone.utc)
   with patch.dict('os.environ',{'GITHUB_STEP_SUMMARY':''}):
    self.assertEqual(len(h.run(None,2010,2026,clock=now,dry_run=True)[0]),1);self.assertFalse(writes)
    self.assertEqual(len(h.run(None,2010,2026,clock=now)[0]),1);self.assertEqual(writes,['SOURCE_IMPORT','CRAWL_LOG'])
    self.assertFalse(h.run(None,2010,2026,clock=now)[0]);self.assertNotIn('BOX_OFFICE',writes)
if __name__=='__main__':unittest.main()
