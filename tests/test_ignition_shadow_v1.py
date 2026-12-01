from scanner.ignition_shadow_v1 import inspect_ignition
from scanner.extreme_momentum_v1 import MS

def fixture(s):
 r=[dict(t=i*MS,o=100,c=100,h=100.05,l=99.95,quote_volume=100,taker_buy_quote_volume=50) for i in range(61)]
 c=100+s*.3
 r[-1].update(c=c,h=max(c,100),l=min(c,100),taker_buy_quote_volume=80 if s==1 else 20)
 return r

def test_break_both():
 for s,d in [(1,'LONG'),(-1,'SHORT')]:
  x=inspect_ignition(fixture(s),d,close_ms=61*MS)
  assert x['state']=='VERIFIED' and x['first_break'] and x['break_pct']>0 and not x['ready']

def test_gap_and_future():
 r=fixture(1)
 assert inspect_ignition(r,'LONG',close_ms=60*MS)['state']=='UNVERIFIED'
 r[-2]['t']-=MS
 assert inspect_ignition(r,'LONG',close_ms=61*MS)['state']=='UNVERIFIED'
