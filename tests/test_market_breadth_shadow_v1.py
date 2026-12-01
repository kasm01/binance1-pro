from scanner.market_breadth_shadow_v1 import snapshot,classify
from scanner.extreme_momentum_v1 import MS

def bars(direction=1):
 return [{'t':i*MS,'c':100+direction*i*.1,'quote_volume':100,'taker_buy_quote_volume':55} for i in range(61)]

def test_aligned_and_relative():
 u=['A','B','C']; h={s:bars(-1) for s in u+['BTCUSDT','ETHUSDT']}
 h['A']=bars(1)
 x=snapshot(h,u,close_ms=61*MS)
 assert x['direction']=='SHORT'
 assert classify(x,'A','LONG')=='COUNTER_RELATIVE_STRENGTH'
 assert classify(x,'B','SHORT')=='ALIGNED'
 assert not x['order_authorized']

def test_missing_and_future():
 u=['A','B'];h={s:bars() for s in u+['BTCUSDT','ETHUSDT']}
 assert snapshot(h,u,close_ms=60*MS)['state']=='UNVERIFIED'
 h.pop('ETHUSDT')
 assert snapshot(h,u,close_ms=61*MS)['state']=='UNVERIFIED'
