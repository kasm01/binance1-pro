"""Symmetric direction-normalized ignition evidence, shadow only."""
import math
def classify(ret1,flow1,vol1,break_noise,prior5_noise,flow_delta):
 v=(ret1,flow1,vol1,break_noise,prior5_noise,flow_delta)
 if not all(math.isfinite(x) for x in v):return 'UNVERIFIED'
 if prior5_noise>=3:return 'EXTENSION_CAUTION'
 if ret1<.10 or flow1<.20 or vol1<1.2:return 'OBSERVE'
 if break_noise>0 and flow_delta>=.05:return 'BREAKOUT'
 if prior5_noise<0 and flow_delta>=.20:return 'REVERSAL_IGNITION'
 if prior5_noise>=0 and flow_delta>=.10:return 'CONTINUATION_IGNITION'
 return 'OBSERVE'
