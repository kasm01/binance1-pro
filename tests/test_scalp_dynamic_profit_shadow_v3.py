from scanner.scalp_dynamic_profit_shadow_v3 import DynamicProfit,compare
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
import pytest
@pytest.mark.parametrize('noise',[.05,.2,.6])
def test_base_parity(noise):
 for path in [[0,.1,.3,.5,.8,.9,.7],[0,-.1,-.8],[0,.2,.4,.6,1.,2.,1.8],[0,.1,.1]]:
  a=DynamicProfit(noise,1,'BASE');b=TickProfit(2,noise,True,0,.75,300)
  for i,r in enumerate(path):
   t=i*60;x=a.update(t,r);y=b.update(t,r)
   assert x==y
   if x:break
def test_monotone_lock():
 a=DynamicProfit(.2,-1,'EARLY')
 a.update(0,.5);v=a.lock;a.update(1,.7)
 assert a.lock>=v
def test_stop_priority():
 a=DynamicProfit(.2,1,'FLOW_TIGHT');assert a.update(0,-.8)=='STOP'
def test_missing():
 assert all(v['state']=='UNAVAILABLE' for v in compare([],0,'LONG',.2,1).values())
