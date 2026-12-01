"""Causal tick exit signals, research only."""
from math import isfinite
LADDER=((.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2.,.20),(2.5,.20))
def levels(lev,noise,adaptive):
 if not isfinite(noise) or noise<=0:raise ValueError('invalid noise')
 # Volatility scaled price thresholds, cost floor, bounded adaptation.
 scale=max(.8,min(2.,noise/.20))*lev/3 if adaptive else 1.
 return tuple((max(.14*lev+g*scale+.05,a*scale),g*scale) for a,g in LADDER)
class TickProfit:
 def __init__(self,lev,noise,adaptive=False,validation=0,stop=None,horizon=900):
  self.levels=levels(lev,noise,adaptive);self.validation=validation;self.stop=stop;self.horizon=horizon;self.peak=0.;self.last=-1;self.done=False;self.checked=False
 def update(self,age,roi):
  if self.done or age<self.last or not isfinite(roi):raise ValueError('invalid observation')
  self.last=age;self.peak=max(self.peak,roi)
  gb=next((g for a,g in reversed(self.levels) if self.peak>=a),None)
  reason=None
  if self.stop is not None and roi<=-self.stop:reason='STOP'
  elif gb is not None and roi<=self.peak-gb:reason='LOCK'
  elif age>=self.horizon:reason='TIME'
  elif self.validation and age>=self.validation and not self.checked:
   self.checked=True
   if self.peak<self.levels[0][0] and roi<=-.30:reason='FAILED_VALIDATION'
  self.done=reason is not None
  return reason
