"""Closed-bar flow/momentum confirmation; no execution authority."""
import math
def failed(age,roi,peak,arm,flow,momentum,noise):
 if not all(math.isfinite(v) for v in (age,roi,peak,arm,flow,momentum,noise)) or noise<=0:return False
 return age>=2 and peak<arm and roi<=-.30 and flow<=-.20 and momentum<=-.5*noise
