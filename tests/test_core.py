import unittest
from crawl import film_record, parse_bov
from export_json import clean, PUBLIC
class Core(unittest.TestCase):
 def test_release_separate(self):
  r=film_record({'id':1,'title':'Test','release_date':'2025-01-01','production_countries':[{'iso_3166_1':'VN'}],'release_dates':{'results':[{'iso_3166_1':'VN','release_dates':[{'type':3,'release_date':'2026-02-01T00:00:00Z'}]}]}})
  self.assertEqual(r['release_year'],'2026');self.assertNotIn('production_year',r)
 def test_no_private(self):
  r=clean([{'name':'Test','phone':'private','source_url':'https://example.com'}],PUBLIC['TALENTS']);self.assertNotIn('phone',r[0])
 def test_source(self):self.assertEqual(clean([{'title':'No source'}],PUBLIC['FILMS']),[])
 def test_bov_candidate(self):self.assertIsNone(parse_bov('<h1>Nothing</h1>','https://example.com/movie/a/'))
if __name__=='__main__':unittest.main()
