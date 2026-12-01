from scanner.adaptive_market_gate_shadow_v1 import *
def test_phase():
 assert intensity_quantile(1.4,1,1.5,1,.2,1)[0]==.98
 assert intensity_quantile(3,1,2,4,.3,1)[0]==.995
 assert intensity_quantile(.5,1,.5,0,0,.7)[0]==.995
def test_history():
 a=np.linspace(.01,.5,200)
 assert thresholds(a,[])[0]==thresholds(a,[])[1]
 assert thresholds(a,np.ones(200))[1]<=1.25*thresholds(a,[])[0]
 assert thresholds([],[])==(None,None)
