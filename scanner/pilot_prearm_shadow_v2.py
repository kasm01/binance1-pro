"""Preparation memory with bounded weak periods, never order authority."""
from scanner.pilot_quality_shadow_v2 import preparation
class PreArm:
 def __init__(self,threshold=50,ttl_minutes=45,grace=3):
  self.threshold=threshold;self.ttl=ttl_minutes*60000;self.grace=grace;self.last={};self.arms={}
 def update(self,symbol,direction,t,look):
  k=(symbol,direction)
  if self.last.get(k,-1)>=t:raise ValueError('non-increasing time')
  if self.last.get(k,t-60000)!=t-60000:self.arms.pop(k,None)
  self.last[k]=t;p=preparation(look);a=self.arms.get(k)
  if p is None or p['regime']=='NEUTRAL' or (a and (a['regime']!=p['regime'] or t-a['start']>=self.ttl)):
   self.arms.pop(k,None);a=None
  if p is None or p['regime']=='NEUTRAL':return None
  strong=p['score']>=self.threshold
  if not strong and (a is None or a['weak']>=self.grace or p['score']<self.threshold-10):
   self.arms.pop(k,None);return None
  if a is None:a=dict(start=t,regime=p['regime'],weak=0,strong_minutes=0)
  a=dict(a,t=t,score=p['score'],weak=0 if strong else a['weak']+1,strong_minutes=a['strong_minutes']+int(strong),lead_minutes=(t-a['start'])/60000,state='ARMED' if strong else 'TEMPORARY_WEAKNESS',order_authorized=False,telegram_ready=False)
  self.arms[k]=a;return a
