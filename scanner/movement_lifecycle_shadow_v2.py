"""Causal research state machine, directional evidence only, no execution."""
from math import isfinite
from dataclasses import dataclass
@dataclass(frozen=True)
class Evidence:
 t:int
 regime:int
 prep:float
 ret:float
 flow:float
 extension:float
 quality:float
class Lifecycle:
 def __init__(self):
  self.last={};self.phase={};self.origin={}
 def observe(self,symbol,direction,e):
  if direction not in ('LONG','SHORT') or type(e.t)!=int or e.regime not in (-1,0,1) or not all(isfinite(x) for x in (e.prep,e.ret,e.flow,e.extension,e.quality)) or not (0<=e.prep<=100 and -1<=e.flow<=1 and 0<=e.quality<=1):raise ValueError('invalid evidence')
  k=symbol,direction;old=self.last.get(k);prev=self.phase.get(k,'PREPARATION')
  if old and e.t<=old.t:raise ValueError('nonmonotonic evidence')
  if old and (e.t-old.t>60000 or old.regime!=e.regime):
   old=None;prev='PREPARATION';self.origin.pop(k,None)
  impulse=e.ret>=.10 and e.flow>=.20 and e.quality>=.52
  delta=e.flow-old.flow if old else None
  if prev in ('IGNITION','EXPANSION','EXHAUSTION') and e.ret<=-.10 and e.flow<=-.20:state='REVERSAL'
  elif prev in ('IGNITION','EXPANSION','EXHAUSTION') and (e.extension>=3 or (delta is not None and delta<=-.25 and e.ret<old.ret)):state='EXHAUSTION'
  elif prev in ('IGNITION','EXPANSION') and impulse and e.ret>=old.ret and delta>=-.10:state='EXPANSION'
  elif prev=='EXHAUSTION':state='EXHAUSTION'
  elif impulse and e.extension<3 and e.regime!=0 and prev in ('PREPARATION','PRE_ARM'):
   state='IGNITION';self.origin[k]=e.t
  elif prev in ('IGNITION','EXPANSION'):state=prev
  elif prev=='REVERSAL':state='PREPARATION';self.origin.pop(k,None)
  elif e.prep>=50 and e.regime!=0:state='PRE_ARM'
  else:state='PREPARATION'
  self.last[k]=e;self.phase[k]=state
  return dict(state=state,previous=prev,regime=e.regime,flow_delta=delta,origin_ms=self.origin.get(k),t=e.t,order_authorized=False)
