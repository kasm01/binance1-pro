from scanner.scalp_barrier_label_v1 import label
from scanner.movement_lifecycle_shadow_v2 import Lifecycle,Evidence
import pytest
def test_arm_first():
 a=label([(1,1250,100),(2,1300,101),(3,1400,98),(4,61250,99)],1000,'LONG',.2,1.25,60)
 assert a['state']=='ARM_FIRST' and a['hit_ms']==1300
def test_stop_first_short():
 a=label([(1,1250,100),(2,1300,101),(3,1400,98),(4,61250,99)],1000,'SHORT',.2,1.25,60)
 assert a['state']=='STOP_FIRST'
def test_gap_and_timeout():
 assert label([(1,1250,100),(3,61250,100)],1000,'LONG',.2,1.25,60)['reason']=='BAD_TICKS'
 assert label([(1,1250,100),(2,61251,101)],1000,'LONG',.2,1.25,60)['state']=='TIMEOUT'
def test_latency():
 a=label([(1,1000,90),(2,1250,100),(3,61250,100)],1000,'LONG',.2,1.25,60)
 assert a['entry']==100 and a['state']=='TIMEOUT'
def test_lifecycle():
 l=Lifecycle()
 def f(t,r,flow,ext=1):return l.observe('INJUSDT','LONG',Evidence(t,1,60,r,flow,ext,.9))['state']
 assert f(1000,.01,.1)=='PRE_ARM'
 assert f(2000,.12,.4)=='IGNITION'
 assert f(3000,.2,.5)=='EXPANSION'
 assert f(4000,.1,.1)=='EXHAUSTION'
 assert f(5000,-.2,-.4)=='REVERSAL'
 with pytest.raises(ValueError):f(5000,.2,.5)
 assert f(70000,.01,.1)=='PRE_ARM'
