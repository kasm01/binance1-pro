"""Close-sampled research exits. Fill at NEXT open in replay, never order authority."""
from math import isfinite
LADDER=((.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2.,.20),(2.5,.20))
class ProfitManagement:
 def __init__(self,leverage=2,regime=1,profile='HYBRID',stop=None):
  self.leverage=leverage;self.regime=regime;self.profile=profile;self.stop=stop
  self.peak=0.;self.age=0;self.done=False
 def update(self,roi):
  if self.done or not isfinite(roi):raise ValueError('invalid or terminal observation')
  self.age+=1;self.peak=max(self.peak,roi)
  horizon=5 if self.profile=='TIME5' or (self.profile in ('MODE','MODE_VALIDATION') and self.regime==1) else 15
  reason=None
  if self.stop is not None and roi<=-self.stop:reason='STOP'
  if reason is None and self.profile not in ('TIME5','TIME15'):
   gb=next((g for a,g in reversed(LADDER) if self.peak>=a),None)
   if gb is not None and roi<=self.peak-gb:reason='LOCK'
   if reason is None and self.profile=='MODE_VALIDATION' and self.age>=2 and self.peak<.60 and roi<=-.60:reason='FAILED_VALIDATION'
  if reason is None and self.age>=horizon:reason='TIME'
  self.done=reason is not None
  return reason
