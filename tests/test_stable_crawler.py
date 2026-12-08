import io, sys, unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch
import requests
import crawl, enrich, revenue
from export_json import revenue_coverage, source_health
from test_revenue import U,V,F,HTML,T,ARCH,BOV,ARCHIVE

class RangeTests(unittest.TestCase):
    def test_validation(self):
        self.assertTrue(revenue.valid_range(2019,2026))
        self.assertFalse(revenue.valid_range(2026,2019))
        self.assertFalse(revenue.valid_range(None,2026))
        with self.assertRaises(ValueError):revenue.run(None,year_range=(2019,2026))
    def test_year_precedence(self):
        self.assertEqual(revenue.release_year({'release_year':'2020','release_date_vn':'2021-01-01'}),2021)
        self.assertEqual(revenue.release_year({'release_year':'2020'},'2022-02-01'),2022)
        self.assertIsNone(revenue.release_year({'release_year':'unknown'}))
    def test_skip_known_outside(self):
        q={U:{'status':'ok'},V:{'status':'pending'}};m={U:{'film_id':F['film_id'],'status':'verified','release_date_vn':'2026-12-01'}}
        self.assertEqual(revenue.select_jobs(q,m,{F['film_id']:F},{U},T,10,set(),(2019,2025)),[V])
        self.assertIn(U,revenue.select_jobs(q,m,{F['film_id']:F},{U},T,10,set()))
    def test_filter_unknown_link_then_reuse_mapping(self):
        data={'FILMS':[F.copy()]}; calls=[]
        def read(book,tab):return [x.copy() for x in data.get(tab,[])]
        def up(book,tab,rows):
            from schema import SCHEMA
            k=SCHEMA[tab][0];old={r[k]:r for r in data.get(tab,[])}
            for r in rows:old.setdefault(r[k],{}).update({a:b for a,b in r.items() if b not in ('',None)})
            data[tab]=list(old.values());return len(rows)
        def fetch(url):
            calls.append(url)
            if url==U:return HTML
            if url in (BOV,ARCHIVE,ARCHIVE+'page/2/'):return '<a href="'+U+'">Film</a>'
            raise AssertionError(url)
        with patch('revenue.read_rows',read),patch('revenue.upsert',up),patch('revenue.insert_reviews',lambda b,r:None):
            a=revenue.run(None,True,fetch,T,(2019,2025));self.assertEqual(a[0],0);self.assertIn('outside=1',a[2]);self.assertEqual(len(data['BOX_OFFICE_MAPPING']),1)
            calls.clear();b=revenue.run(None,True,fetch,T,(2019,2025));self.assertNotIn(U,calls);self.assertEqual(b[0],0)
            c=revenue.run(None,True,fetch,T,(2026,2026));self.assertEqual(c[0],1);self.assertEqual(len(data['BOX_OFFICE']),1)
    def test_cli_range_forwarding(self):
        with patch.object(sys,'argv',['revenue.py','--historical','--start','2019','--end','2025']),patch('revenue.spreadsheet',return_value=None),patch('revenue.init_sheet'),patch('revenue.upsert'),patch.dict('os.environ',{'BOV_ALLOWED':'true'}),patch('revenue.run',return_value=(0,'success','ok')) as run:
            revenue.main();self.assertEqual(run.call_args.kwargs['year_range'],(2019,2025))

class WikidataTests(unittest.TestCase):
    def fixture(self,failures):
        ids=[{'film_id':f'tmdb:{i}'} for i in range(1,46)];calls=[];writes=[];sleeps=[]
        def read(b,t):return ids if t=='FILMS' else []
        class Resp:
            def __init__(self,mid):self.mid=mid
            def raise_for_status(self):pass
            def json(self):return {'results':{'bindings':[{'mid':{'value':self.mid},'item':{'value':'http://www.wikidata.org/entity/Q123'},'distributorLabel':{'value':'Distributor'}}]}}
        def fetch(url,**kw):
            import re
            nums=re.findall(r'"(\d+)"',kw['params']['query']);calls.append(nums)
            if len(calls) in failures:raise requests.ReadTimeout('sensitive detail')
            return Resp(nums[0])
        def up(b,t,rs):writes.extend(rs);return len(rs)
        with patch('enrich.read_rows',read),patch('enrich.upsert',up):out=enrich.wikidata(None,fetch=fetch,sleep=sleeps.append)
        return out,calls,writes,sleeps
    def test_retry_and_small_batch(self):
        result,calls,writes,sleeps=self.fixture({1});self.assertEqual(result[2],'success');self.assertEqual(len(calls),4);self.assertEqual(calls[0],calls[1]);self.assertTrue(all(len(x)<=15 for x in calls));self.assertEqual(len(writes),3);self.assertIn(4,sleeps)
    def test_partial_preserves_success(self):
        result,calls,writes,_=self.fixture({2,3,4,5});self.assertEqual(result[2],'partial');self.assertEqual(result[0],1);self.assertEqual(len(writes),1);self.assertNotIn('sensitive detail',result[1])
    def test_all_failed_bounded(self):
        result,calls,writes,_=self.fixture({1,2,3,4});self.assertEqual(result[2],'failed');self.assertEqual(len(calls),4);self.assertIn('deferred=15',result[1]);self.assertEqual(writes,[])
    def test_enrich_optional_failure_does_not_exit(self):
        logs=[]
        def up(b,t,rs):
            if t=='CRAWL_LOG':logs.extend(rs)
        with patch.object(sys,'argv',['crawl.py','--enrich-only']),patch.dict('os.environ',{'TMDB_ALLOWED':'true','WIKIDATA_ALLOWED':'true','RSS_ALLOWED':'true'}),patch('crawl.spreadsheet'),patch('crawl.init_sheet'),patch('crawl.read_rows',return_value=[]),patch('crawl.upsert',up),patch('crawl.enrich_tmdb',return_value=(1,'ok')),patch('crawl.wikidata',return_value=(0,'ReadTimeout','failed')),patch('crawl.feeds',side_effect=requests.ReadTimeout('private')),patch('crawl.process_imports',return_value=(0,'ok')),redirect_stdout(io.StringIO()):crawl.main()
        self.assertEqual([(r['source'],r['status']) for r in logs],[('TMDB_METADATA','success'),('WIKIDATA','failed'),('RSS','failed'),('SOURCE_IMPORT','success')])
    def test_storage_error_is_fatal(self):
        with patch.object(sys,'argv',['crawl.py','--enrich-only']),patch.dict('os.environ',{'TMDB_ALLOWED':'false','WIKIDATA_ALLOWED':'true','RSS_ALLOWED':'false'}),patch('crawl.spreadsheet'),patch('crawl.init_sheet'),patch('crawl.read_rows',return_value=[]),patch('crawl.upsert'),patch('crawl.wikidata',side_effect=RuntimeError('sheet failure')),patch('crawl.process_imports',return_value=(0,'ok')),redirect_stdout(io.StringIO()),self.assertRaises(SystemExit):crawl.main()

class QualityTests(unittest.TestCase):
    def test_coverage(self):
        f=[F,{**F,'film_id':'x','release_year':'2020','release_date_vn':''},{**F,'film_id':'y','release_year':'','release_date_vn':''},F]
        out=revenue_coverage(f,[{'film_id':F['film_id']},{'film_id':'orphan'}]);self.assertEqual(sum(x['films'] for x in out),3);self.assertEqual(sum(x['with_revenue'] for x in out),1);self.assertEqual(out[-1]['year'],'unknown');self.assertEqual(out[1]['vn_date_with_revenue'],1)
    def test_health(self):
        rows=[{'source':'BOV_REVENUE_131','status':'success','finished_at':'2026-12-07T00:00:00+00:00'},{'source':'BOV_REVENUE_133','status':'partial','finished_at':'2026-12-08T00:00:00+00:00'}]
        self.assertEqual(source_health(rows),[{'source':'BOV_REVENUE','status':'partial','last_attempt':rows[1]['finished_at'],'last_success':rows[0]['finished_at']}])
