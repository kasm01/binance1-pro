"""Causal candidate-pressure evidence; no fixed quota, no order authority."""
from collections import deque,Counter
from math import isfinite,log1p
class CandidateDensity:
    def __init__(self,universe,window_ms=3600000):
        self.universe=frozenset(universe);self.window=window_ms
        self.rows=deque();self.last=None
    def observe_batch(self,t,events):
        # All decisions for same timestamp use identical strictly earlier history.
        if type(t) is not int or (self.last is not None and t<=self.last):
            raise ValueError('non-increasing batch time')
        events=list(events);keys=set()
        for s,d,r in events:
            if s not in self.universe or d not in ('LONG','SHORT') or r not in ('CONTINUATION','REVERSAL','NEUTRAL') or (s,d,r) in keys:raise ValueError('invalid event')
            keys.add((s,d,r))
        while self.rows and self.rows[0][0]<t-self.window:self.rows.popleft()
        out={}
        for s,d,r in events:
            z={}
            for mins in (15,30,60):
                a=[x for x in self.rows if t-mins*60000<=x[0]<t]
                z[str(mins)]=dict(total=len(a),same_coin=sum(x[1]==s for x in a),same_direction=sum(x[2]==d for x in a),distinct_coins=len({x[1] for x in a}))
            n=z['15']['same_coin'];g=z['15']['same_direction']
            # Bounded exploratory threshold increase, not a rejection or quota.
            adjustment=min(.15,.035*log1p(n)+.025*log1p(g/max(1,len(self.universe))))
            out[(s,d,r)]=dict(state='DENSITY_EVIDENCE',counts=z,threshold_multiplier=1+adjustment,order_authorized=False,telegram_ready=False)
        self.rows.extend((t,*e) for e in events);self.last=t
        return out
def apply_density(base,evidence):
    if not isfinite(base) or not 0<base<=1:raise ValueError('base')
    return min(1.,base*evidence['threshold_multiplier'])
