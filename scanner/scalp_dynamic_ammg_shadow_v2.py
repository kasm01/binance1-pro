"""Causal research-only signed ROI gate. No execution authority."""
from dataclasses import dataclass
from collections import deque
from math import isfinite
import numpy as np
from scanner.adaptive_market_gate_shadow_v1 import intensity_quantile
HOUR=3600000
DAY=24*HOUR
@dataclass(frozen=True)
class Observation:
    observed_ms:int
    edge:float
class DynamicAMMG:
    def __init__(self, baselines, *, frozen_before_ms, min_history=120, floor=.05, max_shift=.25):
        if type(frozen_before_ms)!=int or min_history<2 or not isfinite(floor) or floor<.05 or not isfinite(max_shift) or not 0<=max_shift<=1:
            raise ValueError('configuration')
        self.frozen_before_ms=frozen_before_ms
        self.min_history=min_history;self.floor=floor;self.max_shift=max_shift
        self.base={}
        for key,values in baselines.items():
            self.check_key(key)
            a=tuple(float(v) for v in values)
            if not all(isfinite(v) for v in a):raise ValueError('baseline')
            self.base[key]=a
        self.history={};self.last={};self.cache={}
    @staticmethod
    def check_key(key):
        if not isinstance(key,tuple) or len(key)!=4 or not isinstance(key[0],str) or not key[0] or key[1] not in ('LONG','SHORT') or key[2] not in (-1,1) or key[3] not in ('P1','P2','P3','P4','P5'):
            raise ValueError('key')
    def observe(self,key,observed_ms,edge,*,ev_verified,range5,range45,volume5,extension,flow,market_ratio):
        self.check_key(key)
        if type(observed_ms)!=int or observed_ms<self.frozen_before_ms or observed_ms<=self.last.get(key,-1) or not isfinite(edge):
            raise ValueError('noncausal observation')
        if type(ev_verified)!=bool:raise ValueError('verification')
        h=self.history.setdefault(key,deque())
        while h and h[0].observed_ms<observed_ms-DAY:h.popleft()
        q,state=intensity_quantile(range5,range45,volume5,extension,flow,market_ratio)
        a=self.base.get(key,())
        result=dict(state='REJECT',reason='BASELINE_MISSING',order_authorized=False,market_state=state,quantile=q,prior_n=len(h),baseline_n=len(a),threshold=None,edge=edge)
        # Compute each quantile once per UTC hour using only observations
        # strictly earlier than the decision. All scores, not just passes.
        if len(a)>=self.min_history:
            hour=observed_ms//HOUR
            ck=(key,q)
            cached=self.cache.get(ck)
            if cached is None or cached[0]!=hour:
                base=float(np.quantile(a,q))
                roll=float(np.quantile([v.edge for v in h],q)) if len(h)>=self.min_history else None
                span=self.max_shift*max(abs(base),self.floor)
                adjusted=base if roll is None else float(np.clip(.5*base+.5*roll,base-span,base+span))
                threshold=max(self.floor,adjusted)
                cached=(hour,threshold,base,roll)
                self.cache[ck]=cached
            _,threshold,base,roll=cached
            result.update(threshold=threshold,base_threshold=base,rolling_threshold=roll)
            if state=='UNKNOWN':result['reason']='MARKET_UNKNOWN'
            elif not ev_verified:result['reason']='EV_UNVERIFIED'
            elif edge<self.floor:result['reason']='FINANCIAL_FLOOR'
            elif edge<threshold:result['reason']='BELOW_DYNAMIC_GATE'
            else:result.update(state='SHADOW_PASS',reason='GATE_PASS')
        h.append(Observation(observed_ms,edge));self.last[key]=observed_ms
        return result
