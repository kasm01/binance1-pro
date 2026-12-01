import numpy as np
from scanner.pilot_correlation_risk_shadow_v1 import correlation,conflict
from scanner.pilot_flow_exit_shadow_v1 import failed
def test_causal():
 x=np.array([[1,2,3,4,5],[1,2,3,4,-100.]])
 assert np.allclose(correlation(x,4,(4,)),np.ones((2,2)))
 assert correlation(x,3,(4,)) is None
def test_signed():
 a={'symbol':'A','direction':'LONG'};b={'symbol':'B','direction':'LONG'}
 assert conflict(np.ones((2,2)),{'A':0,'B':1},a,[b])
 b['direction']='SHORT';assert not conflict(np.ones((2,2)),{'A':0,'B':1},a,[b])
def test_flow():
 assert failed(2,-.4,.1,.6,-.3,-.2,.2)
 assert not failed(2,-.4,.1,.6,.3,-.2,.2)
 assert not failed(2,-.4,.1,.6,-.3,.2,.2)
 assert not failed(2,-.4,.7,.6,-.3,-.2,.2)
