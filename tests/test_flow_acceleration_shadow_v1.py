from scanner.flow_acceleration_shadow_v1 import inspect_acceleration
from scanner.extreme_momentum_v1 import MS

def fixture(sign=1):
    out=[]
    for i in range(61):
        c=100+sign*.2*max(0,i-57)
        out.append(dict(t=i*MS,o=c,h=c+.1,l=c-.1,c=c,quote_volume=200 if i>=58 else 100,taker_buy_quote_volume=(140 if sign==1 else 60) if i>=58 else 50))
    return out

def test_symmetric():
    for sign,d in [(1,'LONG'),(-1,'SHORT')]:
        x=inspect_acceleration(fixture(sign),d,close_ms=61*MS)
        assert x['state']=='VERIFIED' and x['flow_delta']>.3 and x['persistence']==3
        assert not x['order_authorized'] and not x['ready']

def test_invalid():
    b=fixture();assert inspect_acceleration(b,'LONG',close_ms=60*MS)['state']=='UNVERIFIED'
    b[-1]['taker_buy_quote_volume']=None
    assert inspect_acceleration(b,'LONG',close_ms=61*MS)['state']=='UNVERIFIED'
