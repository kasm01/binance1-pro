"""Bounded, causal phase and partial-book evidence, no trade authority."""
from collections import deque
from math import isfinite
class MotionMemory:
    def __init__(self):self.data={}
    def observe(self,symbol,direction,minute,phase):
        out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
        t=phase.get('cutoff_ms')
        if direction not in ('LONG','SHORT') or type(t) is not int or not minute<t<minute+60000 or phase.get('state')=='UNVERIFIED':return out
        k=(symbol,direction);q=self.data.setdefault(k,deque(maxlen=24))
        if q and t<=q[-1]['t']:return out
        q.append(dict(t=t,state=phase['state']))
        recent=[x for x in q if minute<x['t']<=t]
        prior=recent[:-1];warnings=sum(x['state'] in ('DIVERGENCE_CAUTION','EXTENSION_CAUTION') for x in prior)
        return dict(out,state='MEMORY_EVIDENCE',trace=recent,prior_warnings=warnings,previous_state=prior[-1]['state'] if prior else None)
def book_features(bids,asks,exchange_ms,received_ms):
    if type(exchange_ms) is not int or type(received_ms) is not int or not -1000<=received_ms-exchange_ms<=2000:return None
    try:
        b=[(float(p),float(q)) for p,q in bids];a=[(float(p),float(q)) for p,q in asks]
        if not b or not a or any(not isfinite(p) or not isfinite(q) or min(p,q)<=0 for p,q in b+a):return None
        if any(y[0]>=x[0] for x,y in zip(b,b[1:])) or any(y[0]<=x[0] for x,y in zip(a,a[1:])) or b[0][0]>=a[0][0]:return None
        mid=(b[0][0]+a[0][0])/2
        def imbalance(n):
            x=sum(p*q for p,q in b[:n]);y=sum(p*q for p,q in a[:n]);return (x-y)/(x+y)
        return dict(t=exchange_ms,received_ms=received_ms,mid=mid,spread_bps=10000*(a[0][0]-b[0][0])/mid,imbalance1=imbalance(1),imbalance5=imbalance(5),imbalance20=imbalance(20),bid10=sum(p*q for p,q in b if p>=mid*.999),ask10=sum(p*q for p,q in a if p<=mid*1.001))
    except (TypeError,ValueError,IndexError,ZeroDivisionError):return None
def book_change(trace,cut,observed,direction):
    out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
    if direction not in ('LONG','SHORT') or observed<cut:return out
    def pick(t):
        a=[x for x in trace if 0<=t-x['t']<=1500 and x['received_ms']<=observed]
        return max(a,key=lambda x:x['t']) if a else None
    a,b=pick(cut-5000),pick(cut)
    if not a or not b:return out
    sg=1 if direction=='LONG' else -1
    return dict(out,state='BOOK_EVIDENCE',spread_bps=b['spread_bps'],depth10=min(b['bid10'],b['ask10']),directional_imbalance5=sg*b['imbalance5'],directional_delta5=sg*(b['imbalance5']-a['imbalance5']),mid_ret_pct=sg*100*(b['mid']/a['mid']-1),from_ms=a['t'],to_ms=b['t'])
