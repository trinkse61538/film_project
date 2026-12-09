import unittest
from unittest.mock import Mock, patch
from datetime import timedelta
import revenue as r
from test_revenue import F,U,V,T,HTML

class RedirectTests(unittest.TestCase):
    def fetcher(self, responses, deny=()):
        f=r.PublicFetcher.__new__(r.PublicFetcher)
        f.s=Mock();f.robot=Mock();f.robot.can_fetch.side_effect=lambda a,u:u not in deny
        f.count=0;f.last=0;f.delay=0
        f.s.get.side_effect=responses
        return f
    def response(self, code, location=None, body=HTML):
        x=Mock(status_code=code,text=body,headers={'Content-Type':'text/html'}); 
        if location is not None:x.headers['Location']=location
        return x
    def test_redirect_to_canonical(self):
        f=self.fetcher([self.response(301,V),self.response(200)])
        self.assertEqual(f(U),HTML);self.assertEqual(f.last_url,V);self.assertEqual(f.count,2);self.assertEqual(f.redirects,1)
        self.assertTrue(all(not c.kwargs['allow_redirects'] for c in f.s.get.call_args_list))
    def test_external_login_and_query_redirect_never_followed(self):
        for target in ['https://example.com/movie/a/',r.BOV+'login/',V+'?secret=1','http://'+r.BOV.split('//')[1]+'movie/a/']:
            f=self.fetcher([self.response(301,target)])
            with self.assertRaises(r.SourceError):f(U)
            self.assertEqual(f.count,1)
    def test_robots_redirect_never_followed(self):
        f=self.fetcher([self.response(301,V)],deny=[V]);
        with self.assertRaises(r.SourceError):f(U)
        self.assertEqual(f.count,1)
    def test_loop_not_global_block(self):
        f=self.fetcher([self.response(301,V),self.response(302,U)])
        with self.assertRaises(r.SourceError):f(U)
    def test_real_block_still_stops(self):
        for code in [401,403,429,451]:
            f=self.fetcher([self.response(301,V),self.response(code)])
            with self.assertRaises(r.Blocked):f(U)
    def test_retry_legacy_redirect(self):
        q={U:dict(status='retry',last_error='HTTP 301; stopped, no bypass',next_due=(T+timedelta(hours=12)).isoformat())}
        self.assertEqual(r.select_jobs(q,{}, {},set(),T,10,set()),[U])
        q[U]['last_error']='HTTP 403; stopped, no bypass'
        self.assertEqual(r.select_jobs(q,{}, {},set(),T,10,set()),[])
    def test_parse_spaced_date(self):
        html=HTML.replace('01/12/2026 (Việt Nam)','').replace('Director:', 'Release date: 01 - 12 - 2026</li><li>Director:')
        self.assertEqual(r.parse_page(html,U)['release_date_vn'],'2026-12-01')
    def test_one_day_only_exact_title_director_and_evidence(self):
        row={**r.parse_page(HTML,U),'release_date_vn':'2026-12-02','archive_member':True}
        self.assertEqual(r.match_verified(row,[F]),F)
        for override in [{'director':''},{'title':F['title']+' Phần 2'},{'release_date_vn':'2026-12-04'},{'archive_member':False}]:
            self.assertIsNone(r.match_verified({**row,**override},[F]))
    def test_isolated_redirect_continues_queue(self):
        other={**F,'film_id':'tmdb:2','title':'Phim Khác','original_title':'Phim Khác'}
        direct=r.BOV+'movie/phim-khac/'
        data={'FILMS':[F,other]}
        def read(book,tab):return [x.copy() for x in data.get(tab,[])]
        def up(book,tab,rows):
            from schema import SCHEMA
            k=SCHEMA[tab][0];old={x[k]:x for x in data.get(tab,[])}
            for x in rows:old.setdefault(x[k],{}).update(x)
            data[tab]=list(old.values());return len(rows)
        def fetch(url):
            if url in (r.BOV,r.ARCHIVE):return f'<h4><a href="{U}">A</a></h4><h4><a href="{direct}">B</a></h4>'
            if url==direct:raise r.SourceError('redirect_unresolved')
            if url==U:return HTML
            raise r.SourceError('HTTP 404')
        with patch.object(r,'read_rows',read),patch.object(r,'upsert',up),patch.object(r,'insert_reviews'),patch.dict('os.environ',{'TMDB_ALLOWED':'false'}):
            a=r.run(None,True,fetch,T)
        self.assertEqual(a[0],1);self.assertEqual(a[1],'partial');self.assertIn('attempted=',a[2]);self.assertEqual(len(data['BOX_OFFICE_LATEST']),1)
    def test_canonical_mapping_and_no_duplicate_snapshot(self):
        data={'FILMS':[F]}
        def read(book,tab):return [x.copy() for x in data.get(tab,[])]
        def up(book,tab,rows):
            from schema import SCHEMA
            k=SCHEMA[tab][0];old={x[k]:x for x in data.get(tab,[])}
            for x in rows:old.setdefault(x[k],{}).update(x)
            data[tab]=list(old.values());return len(rows)
        f=self.fetcher([])
        def response(url,**kw):
            if url in (r.BOV,r.ARCHIVE):return self.response(200,body=f'<h4><a href="{U}">A</a></h4><h4><a href="{V}">B</a></h4>')
            if url==U:return self.response(301,V)
            if url==V:return self.response(200)
            return self.response(404)
        f.s.get.side_effect=response
        with patch.object(r,'read_rows',read),patch.object(r,'upsert',up),patch.object(r,'insert_reviews'),patch.dict('os.environ',{'TMDB_ALLOWED':'false'}):
            a=r.run(None,True,f,T);b=r.run(None,True,f,T+timedelta(minutes=1))
        self.assertEqual((a[0],b[0]),(1,0));self.assertEqual(data['BOX_OFFICE'][0]['source_url'],V)
        self.assertEqual(len(data['BOX_OFFICE_MAPPING']),1)
        self.assertEqual(next(x for x in data['BOX_OFFICE_QUEUE'] if x['source_url']==U)['status'],'alias')
