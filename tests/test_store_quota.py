import unittest
from types import SimpleNamespace
from store import rate_limited_client, worksheet

class APIError(Exception):
    def __init__(self, code, headers=None):
        self.response = SimpleNamespace(status_code=code, headers=headers or {})

class Clock:
    def __init__(self): self.t=0; self.sleeps=[]
    def now(self): return self.t
    def sleep(self, n): self.sleeps.append(n); self.t+=n

class Tests(unittest.TestCase):
    def client(self, codes):
        clock=Clock(); starts=[]; codes=iter(codes)
        class Base:
            def request(self, *args, **kwargs):
                starts.append(clock.now()); code=next(codes)
                if isinstance(code, tuple): raise APIError(*code)
                if code!=200: raise APIError(code)
                return 'ok'
        return rate_limited_client(Base, APIError, clock.now, clock.sleep, lambda a,b:0)(),clock,starts
    def test_throttle(self):
        c,_,starts=self.client([200]*45)
        for _ in range(45): self.assertEqual(c.request('get','x'),'ok')
        self.assertEqual(starts[-1],66)
        self.assertTrue(all(b-a>=1.5 for a,b in zip(starts,starts[1:])))
    def test_429_retry(self):
        c,_,starts=self.client([429,429,200]); self.assertEqual(c.request('post','x'),'ok'); self.assertEqual(starts,[0,4,12])
    def test_retry_after(self):
        c,_,starts=self.client([(429,{'Retry-After':'60'}),200]); c.request('get','x'); self.assertEqual(starts,[0,60])
    def test_no_retry_403(self):
        c,_,starts=self.client([403]); self.assertRaises(APIError,c.request,'get','x'); self.assertEqual(len(starts),1)
    def test_no_retry_503_write(self):
        c,_,starts=self.client([503]); self.assertRaises(APIError,c.request,'post','x'); self.assertEqual(len(starts),1)
    def test_bounded_retries(self):
        c,_,starts=self.client([429]*6); self.assertRaises(APIError,c.request,'get','x'); self.assertEqual(len(starts),6)
    def test_worksheet_cache(self):
        class Book:
            calls=0
            def worksheets(self):
                self.calls+=1; return [SimpleNamespace(title='FILMS')]
        b=Book(); self.assertIs(worksheet(b,'FILMS'),worksheet(b,'FILMS')); self.assertEqual(b.calls,1)
