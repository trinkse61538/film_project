import unittest
from coverage import parse_bov_page, match_bov, collect, country_vn

class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.url='https://v1.boxofficevietnam.com/movie/sieu-lua-gap-sieu-lay/'
        self.html='<h3>Siêu Lừa Gặp Siêu Lầy</h3><div>Doanh số</div><h3>121,638,901,945₫</h3><div>Số vé bán ra</div><h3>888,888</h3><li>Director: Võ Thanh Hòa</li><li>Country: Việt Nam</li>'
        self.f={'film_id':'tmdb:1','title':'Siêu Lừa Gặp Siêu Lầy','original_title':'','director':'Võ Thanh Hòa','release_year':'2023','release_date_vn':'2023-03-03','country':'VN'}
    def test_revenue(self):
        r=parse_bov_page(self.html,self.url);self.assertEqual(r['amount'],121638901945);self.assertEqual(match_bov(r,[self.f]),self.f)
    def test_ambiguous(self):
        r=parse_bov_page(self.html,self.url);self.assertIsNone(match_bov(r,[self.f,{**self.f,'film_id':'tmdb:2'}]));self.assertIsNone(match_bov(r,[{**self.f,'director':'Other'}]))
    def test_masked(self):
        r=parse_bov_page(self.html.replace('121,638,901,945₫','888,888₫'),self.url);self.assertIsNone(r['amount'])
    def test_reject_mismatch_date(self):
        r=parse_bov_page(self.html+'<li>Release date: 03/03/2022</li>',self.url);self.assertIsNone(match_bov(r,[self.f]))
    def test_all_cast_roles(self):
        d={'id':1,'title':'Film','production_countries':[{'iso_3166_1':'VN'}],'credits':{'cast':[{'id':x+1,'name':str(x)} for x in range(12)],'crew':[{'id':20,'name':'A','job':'Producer'}]}}
        film,meta,people,credits,companies=collect(d);self.assertEqual(len(film['cast'].split('; ')),12);self.assertEqual(len(credits),13);self.assertTrue(country_vn(d));self.assertIn('Producer',[x['role'] for x in credits]);self.assertEqual(collect(d,{'production_year':'2000'})[0]['production_year'],'2000')
