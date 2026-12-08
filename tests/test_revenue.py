import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from revenue import (parse_page, parse_amount, archive_next, movie_url, slot, cadence, snap_id, latest_rows, run, select_jobs, Blocked, BOV, ARCHIVE)

U=BOV+'movie/sieu-lua-gap-sieu-lay/'
V=BOV+'movie/another/'
F=dict(film_id='tmdb:1',title='Siêu Lừa Gặp Siêu Lầy',original_title='',country='VN',release_date_vn='2026-12-01',release_year='2026',director='Võ Thanh Hòa')
HTML='<h1>Doanh số phòng vé phim Siêu Lừa Gặp Siêu Lầy</h1><ul><li>01/12/2026 (Việt Nam)</li></ul><div>Doanh số</div><h3>121,638,901,945₫</h3><div>Số vé bán ra</div><h3>888,888</h3><li>Director: Võ Thanh Hòa</li>'
T=datetime(2026,12,8,0,0,tzinfo=timezone.utc)
ARCH='<a href="'+U+'">Movie</a><a class="next" href="'+ARCHIVE+'page/2/">Next ›</a>'
class RevenueTests(unittest.TestCase):
    def test_parser(self):
        r=parse_page(HTML,U);self.assertEqual(r['amount'],121638901945);self.assertEqual(r['release_date_vn'],'2026-12-01');self.assertEqual(r['title'],F['title'])
    def test_masked_and_daily(self):
        self.assertIsNone(parse_page(HTML.replace('121,638,901,945₫','888,888₫'),U)['amount']);self.assertIsNone(parse_page(HTML.replace('>Doanh số<','>Doanh thu trong ngày<'),U)['amount']);self.assertIsNone(parse_amount('121 tỷ'));self.assertIsNone(parse_amount('0₫'))
    def test_conflict(self):
        self.assertIsNone(parse_page(HTML+'<div>Doanh số</div><h3>1.000.000₫</h3>',U)['amount'])
    def test_hidden(self):
        self.assertEqual(parse_page(HTML+'<div style="display:none"><div>Doanh số</div><h3>999.000₫</h3></div>',U)['amount'],121638901945)
    def test_pagination(self):
        self.assertEqual(archive_next(ARCH,ARCHIVE),2);self.assertEqual(archive_next('<a href="https://example.org/page/2/" rel="next">Next</a>',ARCHIVE),1);self.assertEqual(movie_url(BOV,'https://example.org/movie/abc/'),'')
    def test_slot(self):
        self.assertEqual(slot(T),('2026-12-08','AM'));self.assertEqual(slot(T+timedelta(hours=12)),('2026-12-08','PM'));self.assertNotEqual(snap_id('x',U,T),snap_id('x',U,T+timedelta(hours=12)))
    def test_cadence(self):
        self.assertEqual(cadence(F,T)[0],'HOT');self.assertEqual(cadence({**F,'release_date_vn':'2026-09-25'},T)[0],'WARM');self.assertEqual(cadence({**F,'release_date_vn':'2020-01-01'},T)[0],'COLD')
    def test_queue(self):
        q={U:{'status':'ok'},V:{'status':'pending'}};m={U:{'film_id':F['film_id'],'status':'verified'}}
        self.assertEqual(select_jobs(q,m,{F['film_id']:F},{U},T,10,{snap_id(F['film_id'],U,T)}),[V])
        q[V]['next_due']=(T+timedelta(days=1)).isoformat();self.assertEqual(select_jobs(q,m,{F['film_id']:F},{U},T,10,{snap_id(F['film_id'],U,T)}),[])
    def test_latest(self):
        a=dict(film_id='x',as_of='2026-12-08',scope='VN',revenue_period='total',source_url=U,captured_at='2026-12-08T00:00:00+00:00',revenue_vnd='123');b={**a,'captured_at':'2026-12-08T12:00:00+00:00','revenue_vnd':'130'}
        self.assertEqual(latest_rows([a,b,{**b,'scope':'WORLD','revenue_vnd':'999'}]),[b])
    def integration(self,body=HTML,blocked=False):
        data={'FILMS':[F.copy()]}
        def read(book,tab):return [x.copy() for x in data.get(tab,[])]
        def up(book,tab,rows):
            existing=data.setdefault(tab,[])
            for r in rows:
                from schema import SCHEMA; k=SCHEMA[tab][0];old=next((x for x in existing if x.get(k)==r[k]),None)
                if old is None:existing.append(r.copy())
                else:old.update({x:y for x,y in r.items() if y not in ('',None)})
            return len(rows)
        def fetch(url):
            if url==U:
                if blocked:raise Blocked('HTTP 403')
                return body
            if url==BOV:return '<a href="'+U+'">Film</a>'
            if url==ARCHIVE:return ARCH
            if url==ARCHIVE+'page/2/':return '<a href="'+U+'">Film</a>'
            raise AssertionError(url)
        with patch('revenue.read_rows',read),patch('revenue.upsert',up),patch('revenue.insert_reviews',lambda b,r:data.setdefault('reviews',[]).extend(r)):
            a=run(None,fetch=fetch,t=T);b=run(None,fetch=fetch,t=T+timedelta(minutes=10));c=run(None,fetch=fetch,t=T+timedelta(hours=12))
        return data,(a,b,c)
    def test_two_slots_and_retry(self):
        data,(a,b,c)=self.integration();self.assertEqual((a[0],b[0],c[0]),(1,0,1));self.assertEqual(len(data['BOX_OFFICE']),2);self.assertEqual(len(data['BOX_OFFICE_LATEST']),1);self.assertEqual(len(data['BOX_OFFICE_MAPPING']),1);self.assertEqual(data['BOX_OFFICE_STATE'][0]['next_page'],'1')
    def test_mismatch(self):
        data,(a,b,c)=self.integration(HTML.replace('Võ Thanh Hòa','Other'));self.assertEqual(a[0],0);self.assertTrue(data.get('reviews'));self.assertEqual(data.get('BOX_OFFICE',[]),[])
    def test_blocked(self):
        data,(a,b,c)=self.integration(blocked=True);self.assertEqual(a[1],'partial');self.assertEqual(a[0],0);self.assertEqual(data['BOX_OFFICE_QUEUE'][0]['status'],'retry')
