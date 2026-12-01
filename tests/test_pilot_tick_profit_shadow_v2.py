from scanner.pilot_tick_profit_shadow_v2 import TickProfit,levels
def test_adaptive():
 assert levels(2,.4,True)[0][0]>levels(2,.1,True)[0][0]
 assert all(a-g>.28 for a,g in levels(2,.1,True))
def test_validation():
 p=TickProfit(2,.2,validation=30)
 assert p.update(29,-.4) is None
 assert p.update(30,-.4)=='FAILED_VALIDATION'
def test_lock_stop():
 p=TickProfit(2,.2);assert p.update(1,.7) is None
 assert p.update(2,.55)=='LOCK'
 p=TickProfit(2,.2,stop=2);assert p.update(1,-2.1)=='STOP'
