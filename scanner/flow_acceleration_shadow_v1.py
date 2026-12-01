"""Causal closed-bar features; research only, no order or network authority."""
from statistics import median
from scanner.extreme_momentum_v1 import MS, number

def inspect_acceleration(bars,direction,*,close_ms):
    base={'state':'UNVERIFIED','ready':False,'order_authorized':False,'telegram_ready':False}
    if direction not in ('LONG','SHORT') or type(close_ms) is not int or close_ms%MS or len(bars)<61:return base
    rows=bars[-61:]; sign=1 if direction=='LONG' else -1
    for i,b in enumerate(rows):
        if not isinstance(b,dict) or b.get('t')!=close_ms-(61-i)*MS:return base
        o,h,l,c,q,buy=[number(b.get(k)) for k in ('o','h','l','c','quote_volume','taker_buy_quote_volume')]
        if None in (o,h,l,c,q,buy) or min(o,h,l,c,q)<=0 or not 0<=buy<=q or l>min(o,c) or h<max(o,c,l):return base
    def flow(w):
        return sign*(2*sum(b['taker_buy_quote_volume'] for b in w)/sum(b['quote_volume'] for b in w)-1)
    def ret(a,b):return sign*100*(rows[b]['c']/rows[a]['c']-1)
    qbase=median(b['quote_volume'] for b in rows[:-1])
    f1,f3,f5,prior3=flow(rows[-1:]),flow(rows[-3:]),flow(rows[-5:]),flow(rows[-6:-3])
    r1,r3,r15=ret(-2,-1),ret(-4,-1),ret(-16,-1)
    v1=rows[-1]['quote_volume']/qbase
    vprev=sum(b['quote_volume'] for b in rows[-4:-1])/3/qbase
    b=rows[-1]; span=b['h']-b['l']
    progress=(b['c']-b['l'] if sign==1 else b['h']-b['c'])/span if span>0 else 0
    return dict(base,state='VERIFIED',flow1=f1,flow3=f3,flow5=f5,flow_delta=f3-prior3,
        volume1=v1,volume_prior3=vprev,ret1=r1,ret3=r3,ret15=r15,
        price_accel=r1-ret(-4,-2)/2,progress=progress,
        persistence=sum(flow([z])>0 for z in rows[-3:]),
        impulse_notional_ratio=sign*(2*b['taker_buy_quote_volume']-b['quote_volume'])/qbase)
