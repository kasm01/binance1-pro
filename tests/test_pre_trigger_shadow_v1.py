from scanner.pre_trigger_shadow_v1 import inspect_pre_trigger
from scanner.extreme_momentum_v1 import MS

def bars(sign=1):
 r=[dict(t=i*MS,o=100,h=100.1,l=99.9,c=100,quote_volume=100,taker_buy_quote_volume=50) for i in range(61)]
 c=100+sign*.3
 r[-1].update(c=c,h=max(100,c),l=min(100,c),quote_volume=200,taker_buy_quote_volume=140 if sign==1 else 60)
 return r

def test_symmetric():
 for sign,d in [(1,'LONG'),(-1,'SHORT')]:
  x=inspect_pre_trigger('X',bars(sign),close_ms=61*MS)
  assert x['state']=='PRE_TRIGGER_SHADOW' and x['direction']==d
  assert not x['ready'] and not x['telegram_ready'] and not x['order_authorized']

def test_fail_closed():
 b=bars()
 for change in [{'t':59*MS},{'taker_buy_quote_volume':None},{'quote_volume':0}]:
  r=b[:-1]+[dict(b[-1],**change)]
  assert inspect_pre_trigger('X',r,close_ms=61*MS)['state']=='UNVERIFIED'
 assert inspect_pre_trigger('X',b,close_ms=60*MS)['state']=='UNVERIFIED'

def test_weak_and_stale_context():
 b=bars();b[-1]['taker_buy_quote_volume']=100
 assert inspect_pre_trigger('X',b,close_ms=61*MS)['state']=='NO_PRE_TRIGGER'
 x=inspect_pre_trigger('X',bars(),close_ms=61*MS,context={'close_ms':60*MS},preparation={'close_ms':60*MS,'direction':'LONG','mode':'TREND_CONTINUATION'})
 assert x['market_context']==x['preparation_context']=='UNVERIFIED'
