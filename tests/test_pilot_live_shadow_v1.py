from scanner.pilot_live_shadow_v1 import TradeBuffer
def event(i,t):
 return dict(a=i,T=t,p='10',q='2',m=False)
def test_watermark_and_gap():
 b=TradeBuffer()
 assert b.add(event(10,59900),60000)=='accepted'
 assert not b.covered(60000,65000)
 assert b.add(event(11,65001),65002)=='accepted'
 assert b.covered(60000,65000)
 assert b.add(event(11,65001),65002)=='duplicate'
 assert b.add(event(13,65003),65004)=='gap'
 assert not b.covered(60000,65000)
def test_reconnect_warmup():
 b=TradeBuffer()
 b.add(event(1,60001),60002)
 b.add(event(2,65001),65002)
 assert not b.covered(60000,65000)
