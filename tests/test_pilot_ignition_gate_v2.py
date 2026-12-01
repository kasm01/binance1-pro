from scanner.pilot_ignition_gate_v2 import classify
def test_modes():
 assert classify(.15,.3,1.5,.1,1,.1)=='BREAKOUT'
 assert classify(.15,.3,1.5,-.1,-1,.3)=='REVERSAL_IGNITION'
 assert classify(.15,.3,1.5,-.1,1,.2)=='CONTINUATION_IGNITION'
 assert classify(.15,.3,1.5,.1,4,.3)=='EXTENSION_CAUTION'
 assert classify(float('nan'),.3,1.5,.1,1,.3)=='UNVERIFIED'
