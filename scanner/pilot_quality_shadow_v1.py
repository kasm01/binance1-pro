"""Provisional causal quality score, not a calibrated probability or order permission."""
from math import isfinite
def score(q):
 e=q['evidence'];m=q['micro'];p=e['phase'];b=e['book_change']
 def clip(x):return min(1.,max(0.,x))
 def finite(x):return isinstance(x,(float,int)) and isfinite(x)
 vals=[m.get('ret_pct'),m.get('flow'),m.get('retrace'),p.get('extension5_partial_noise'),p.get('prior3_noise')]
 if not all(map(finite,vals)):return None
 ret,flow,retrace,ext,prior=vals
 # Avoid rewarding unlimited impulse/flow or saturated legacy quality.
 impulse=clip(ret/.15)*clip(1-max(0,ret-.20)/.40)
 flow_score=clip(flow/.4)
 timing=clip(1-max(0,ext)/3)
 recovery=clip((1.5-prior)/3)
 delta=b.get('directional_delta5')
 book=clip((delta+.3)/.6) if b.get('state')=='BOOK_EVIDENCE' and finite(delta) else .5
 memory={'REIGNITION_SHADOW':1.,'REVERSAL_SHADOW':.8,'ORIGIN_UNVERIFIED':.35}.get(q['decision']['state'],.2)
 return 100*(.15*impulse+.15*flow_score+.10*clip(1-retrace)+.20*timing+.15*recovery+.15*book+.10*memory)
