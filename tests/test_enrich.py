import unittest
from enrich import metadata, import_record, match_film, norm
class Enrich(unittest.TestCase):
 def setUp(self): self.films=[dict(film_id='tmdb:1',title='Địa Đạo',release_year='2025')]
 def base(self):return dict(film_id='tmdb:1',source_url='https://example.com/source',kind='revenue',value='120000000000',as_of='2025-05-01',scope='VN',revenue_period='total')
 def test_metadata(self):
  r=metadata(dict(id=1,runtime=25,poster_path='/a.jpg',release_dates={'results':[{'iso_3166_1':'VN','release_dates':[{'type':3,'release_date':'2025-01-01'}]}]}));self.assertEqual(r['format_hint'],'short_candidate');self.assertEqual(r['vn_release_type'],'theatrical');self.assertNotIn('production_year',r)
 def test_no_invent(self):self.assertEqual(metadata(dict(id=1))['vn_release_type'],'unknown')
 def test_revenue(self):
  tab,r=import_record(self.base(),self.films);self.assertEqual(tab,'BOX_OFFICE');self.assertEqual(r['revenue_vnd'],'120000000000');self.assertEqual(r['snapshot_id'],import_record(self.base(),self.films)[1]['snapshot_id'])
 def test_bad_revenue(self):
  for k,v in [('scope','world'),('revenue_period','daily'),('value','120 tỷ'),('as_of','9999-01-01')]:
   r=self.base();r[k]=v
   with self.assertRaises(ValueError):import_record(r,self.films)
 def test_candidate(self):self.assertIn('candidate film_id=tmdb:1',match_film(dict(title='dia dao',release_year='2025'),self.films)[1])
 def test_wrong_id(self):self.assertIsNone(match_film(dict(film_id='tmdb:1',title='wrong'),self.films)[0])
 def test_field_evidence(self):
  tab,r=import_record(dict(self.base(),kind='film',field='production_year',value='2024'),self.films);self.assertEqual(tab,'FIELD_EVIDENCE');self.assertEqual(r['status'],'approved')
 def test_invalid_source(self):
  with self.assertRaises(ValueError):import_record(dict(self.base(),source_url='javascript:bad'),self.films)
