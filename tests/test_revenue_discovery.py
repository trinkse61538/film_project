import unittest
from datetime import timedelta
from unittest.mock import patch
import revenue
from revenue import (match_verified, slug_index, candidate_ids, select_jobs, archive_links, discover_tmdb, parse_page, BOV, ARCHIVE)
from test_revenue import F,U,V,T,HTML

class DiscoveryTests(unittest.TestCase):
    def test_recover_legacy_once(self):
        future=(T+timedelta(days=7)).isoformat()
        q={U:{'status':'review','next_due':future,'last_error':'unmatched_or_no_public_total'},V:{'status':'review','next_due':future,'last_error':'identity_unmatched'}}
        self.assertEqual(select_jobs(q,{}, {},set(),T,10,set()),[U])
        q[U]['last_error']='no_public_total'
        self.assertEqual(select_jobs(q,{}, {},set(),T,10,set()),[])
    def test_never_retry_explicit_foreign(self):
        self.assertEqual(select_jobs({U:{'status':'foreign'}},{},{},set(),T,10,set()),[])
    def test_archive_heading_priority(self):
        self.assertEqual(archive_links(f'<nav><a href="{V}">Other</a></nav><h4><a href="{U}">Film</a></h4>',ARCHIVE),[U])
    def test_slug_not_mapping(self):
        self.assertEqual(candidate_ids(U,slug_index([F])),{F['film_id']})
        self.assertEqual(candidate_ids(U,slug_index([F,{**F,'film_id':'tmdb:2'}])),{'tmdb:1','tmdb:2'})
        self.assertIsNone(match_verified({'title':F['title'],'director':'','release_date_vn':'','amount':100},[F]))
    def test_subtitle_requires_two_confirmations(self):
        r={'title':F['title']+' Phần Một','director':F['director'],'release_date_vn':F['release_date_vn']}
        self.assertEqual(match_verified(r,[F]),F)
        self.assertIsNone(match_verified({**r,'director':''},[F]))
        self.assertIsNone(match_verified({**r,'release_date_vn':'2026-12-02'},[F]))
        self.assertIsNone(match_verified(r,[F,{**F,'film_id':'tmdb:2'}]))
    def test_year_only_requires_archive_and_long_title(self):
        f={**F,'release_date_vn':''}
        r={'title':F['title'],'director':'','release_date_vn':'','source_year':'2026'}
        self.assertIsNone(match_verified(r,[f]));self.assertEqual(match_verified({**r,'archive_member':True},[f]),f)
        self.assertIsNone(match_verified({**r,'archive_member':True,'source_year':'2025'},[f]))
    def test_country_and_conflicting_director(self):
        r=parse_page(HTML,U)
        self.assertIsNone(match_verified(r,[{**F,'country':'US'}]))
        self.assertIsNone(match_verified(r,[{**F,'director':'Other'}]))
    def test_number_title(self):
        self.assertEqual(parse_page(HTML.replace(F['title'],'1990'),U)['title'],'1990')
    def test_reverse_discovery_strict(self):
        d={'id':1,'title':F['title'],'original_title':F['title'],'release_date':'2026-12-01','production_countries':[{'iso_3166_1':'VN'}],'release_dates':{'results':[{'iso_3166_1':'VN','release_dates':[{'type':3,'release_date':'2026-12-01T00:00:00Z'}]}]},'credits':{'crew':[{'job':'Director','name':F['director']}]}}
        r={**parse_page(HTML,U),'archive_member':True}
        def fetch(path,**kwargs):return {'results':[d]} if path=='search/movie' else d
        self.assertEqual(discover_tmdb(r,fetch),d)
        self.assertIsNone(discover_tmdb({**r,'archive_member':False},fetch))
        self.assertIsNone(discover_tmdb({**r,'release_date_vn':'2026-12-02'},fetch))
        self.assertIsNone(discover_tmdb({**r,'amount':None},fetch))

    def test_legacy_queue_recovered_with_direct_discovery(self):
        other={**F,'film_id':'tmdb:42','title':'Phim Mới','original_title':'Phim Mới'}
        direct=BOV+'movie/phim-moi/'
        data={'FILMS':[F,other],'BOX_OFFICE_QUEUE':[dict(queue_id='legacy',source_url=U,status='review',last_error='unmatched_or_no_public_total',next_due=(T+timedelta(days=7)).isoformat(),attempts='1')]}
        # Use real queue ID (upsert key) for the legacy row.
        data['BOX_OFFICE_QUEUE'][0]['queue_id']='bov:'+revenue.key(U)
        def read(book,tab):return [x.copy() for x in data.get(tab,[])]
        def up(book,tab,rows):
            from schema import SCHEMA
            k=SCHEMA[tab][0];old={r[k]:r for r in data.get(tab,[])}
            for r in rows:old.setdefault(r[k],{}).update({a:b for a,b in r.items() if b not in ('',None)})
            data[tab]=list(old.values());return len(rows)
        def fetch(url):
            if url==U:return HTML
            if url==direct:return HTML.replace(F['title'],other['title'])
            if url in (BOV,ARCHIVE):return f'<h4><a href="{U}">Film</a></h4>'
            raise revenue.SourceError('HTTP 404')
        with patch('revenue.read_rows',read),patch('revenue.upsert',up),patch('revenue.insert_reviews',lambda b,r:None),patch.dict('os.environ',{'TMDB_ALLOWED':'false'}):
            a=revenue.run(None,True,fetch,T,(2026,2026));b=revenue.run(None,True,fetch,T,(2026,2026))
        self.assertEqual(a[0],2);self.assertEqual(b[0],0);self.assertEqual({r['film_id'] for r in data['BOX_OFFICE_LATEST']},{F['film_id'],other['film_id']})
        self.assertEqual(next(r for r in data['BOX_OFFICE_QUEUE'] if r['source_url']==U)['last_error'],'none')
        self.assertIn('slug_candidates=1',a[2])
