"""Closed-minute preparation state; no execution authority."""
from scanner.pilot_quality_shadow_v2 import preparation
class PreArm:
 def __init__(self,threshold=55,ttl_minutes=45):
  self.threshold=threshold;self.ttl=ttl_minutes*60000;self.last={};self.arms={}
 def update(self,symbol,direction,t,look):
  k=(symbol,direction)
  if self.last.get(k,-1)>=t:raise ValueError('non-increasing time')
  if self.last.get(k,t-60000)!=t-60000:self.arms.pop(k,None)
  self.last[k]=t
  p=preparation(look)
  if p is None or p['score']<self.threshold or p['regime']=='NEUTRAL':
   self.arms.pop(k,None);return None
  a=self.arms.get(k)
  if a is None or a['regime']!=p['regime'] or t-a['start']>=self.ttl:
   a=dict(start=t,regime=p['regime'])
  a=dict(a,t=t,score=p['score'],lead_minutes=(t-a['start'])/60000,order_authorized=False,telegram_ready=False)
  self.arms[k]=a;return a
