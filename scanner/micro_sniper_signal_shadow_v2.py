"""Research-only causal multi-cut lifecycle. No execution authority.
Input is a certified closed-bar context and a contiguous trade stream prefix.
"""
from dataclasses import dataclass
from math import isfinite
from scanner.micro_sniper_signal_shadow_v1 import inspect
CUTS=(5,10,15,20,30,36)
@dataclass
class Motion:
 t:int
 minute:int
 seconds:int
 phase:str
 origin:int|None
 flow:float|None
 ret:float|None
 first_candidate:int|None
 quiet:int=0
class MicroSniper:
 def __init__(self,ttl_ms=900000):
  if type(ttl_ms)!=int or ttl_ms<60000:raise ValueError('ttl')
  self.ttl=ttl_ms;self.memory={}
 def observe(self,symbol,direction,minute,seconds,trades,context,*,observed_ms,coverage_verified=False):
  if not symbol or direction not in ('LONG','SHORT') or type(minute)!=int or minute%60000 or seconds not in CUTS or type(observed_ms)!=int:raise ValueError('identity')
  cut=minute+seconds*1000
  if not cut<=observed_ms<=cut+3000:raise ValueError('watermark')
  key=symbol,direction;old=self.memory.get(key)
  if old and cut<=old.t:raise ValueError('nonmonotonic')
  first=old.first_candidate if old and old.minute==minute else None
  # A missing cut must not silently certify continuous observations.
  adjacent=old is not None and ((old.minute==minute and CUTS.index(seconds)==CUTS.index(old.seconds)+1) or (minute==old.minute+60000 and old.seconds==36 and seconds==5))
  origin=old.origin if old and old.origin is not None and cut-old.origin<=self.ttl else None
  prev=old.phase if origin is not None and adjacent else 'PREPARATION'
  if not adjacent:origin=None
  out=dict(symbol=symbol,direction=direction,minute=minute,seconds=seconds,observed_ms=observed_ms,order_authorized=False,telegram_ready=False,first_candidate_ms=first)
  f=context.get('features',{})
  reg=context.get('regime');prep=f.get('prep_score');noise=f.get('noise');r5=f.get('ret5')
  ctx=(context.get('close_ms')==minute and reg in (-1,0,1) and all(isinstance(v,(int,float)) and isfinite(v) for v in (prep,noise,r5)) and 0<=prep<=100 and noise>0)
  m=inspect(trades,minute,seconds,direction,coverage_verified=coverage_verified)
  if not ctx or m['state']=='UNVERIFIED':
   self.memory[key]=Motion(cut,minute,seconds,'UNVERIFIED',None,None,None,first)
   return dict(out,state='UNVERIFIED',phase='UNVERIFIED',candidate=False)
  flow=m['flow'];ret=m['ret_pct'];delta=flow-old.flow if adjacent and old.flow is not None else None
  # Closed-bar extension and current partial return: descriptive, not a trend veto.
  ext=max(0.,(r5+ret)/noise)
  impulse=m['state']=='MICRO_CANDIDATE'
  quiet=(old.quiet if adjacent else 0)+1 if abs(ret)<.05 and abs(flow)<.15 else 0
  active=prev in ('IGNITION','EXPANSION','EXHAUSTION')
  if active and ret<=-.10 and flow<=-.20:
   phase='REVERSAL';origin=None
  elif active and (ext>=3 or (delta is not None and delta<=-.25 and ret<old.ret)):
   phase='EXHAUSTION'
  elif quiet>=2:
   phase='PRE_ARM' if prep>=50 else 'PREPARATION';origin=None
  elif prev=='EXHAUSTION':
   phase='EXHAUSTION'
  elif impulse and ext<3:
   phase='EXPANSION' if prev in ('IGNITION','EXPANSION') else 'IGNITION'
   if origin is None:origin=cut
  elif active:
   phase=prev
  else:
   phase='PRE_ARM' if prep>=50 else 'PREPARATION'
  candidate=impulse and phase in ('IGNITION','EXPANSION')
  fresh=candidate and first is None
  if fresh:first=observed_ms
  self.memory[key]=Motion(cut,minute,seconds,phase,origin,flow,ret,first,quiet)
  return dict(out,state='SHADOW_OBSERVATION',phase=phase,previous_phase=prev,regime=reg,origin_ms=origin,flow_delta=delta,extension=ext,candidate=candidate,first_candidate=fresh,first_candidate_ms=first,micro=m)
