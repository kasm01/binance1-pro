from scanner.pilot_live_paper_engine_v4 import MarketWatermark,coin_admissible,SYMBOLS
import pytest
def z(r):return dict(r5=r,r45=1.)
def test_previous_only_exact_minute():
 w=MarketWatermark()
 for i,s in enumerate(SYMBOLS):w.add(s,60000,z(i+1),'REST',64000)
 assert w.previous(120000)==5.5
 assert w.previous(180000) is None
 for s in SYMBOLS[:5]:w.add(s,120000,z(100),'WS',120100)
 assert w.previous(120000)==5.5
 assert w.previous(180000) is None
def test_frozen_quorum_no_late_or_rest():
 w=MarketWatermark()
 for i,s in enumerate(SYMBOLS[:6]):w.add(s,60000,z(i+1),'WS',60100+i)
 assert w.quorum(60000,6,60104) is None
 assert w.quorum(60000,6,60105)==3.5
 w.add(SYMBOLS[6],60000,z(100),'REST',60106)
 w.add(SYMBOLS[7],60000,z(100),'WS',63001)
 assert w.quorum(60000,8,63000) is None
 assert w.quorum(60000,6,63001) is None
 w.add(SYMBOLS[8],60000,z(100),'WS',60200)
 assert w.quorum(60000,6,60200)==3.5
def test_coin_gate():
 assert coin_admissible(60000,63000,'WS',1.)
 assert not coin_admissible(60000,63001,'WS',1.)
 assert not coin_admissible(60000,61000,'REST',1.)
 assert not coin_admissible(60000,61000,'WS',None)
def test_invalid_duplicate():
 w=MarketWatermark();w.add(SYMBOLS[0],60000,None,'WS',60001)
 with pytest.raises(ValueError):w.add(SYMBOLS[0],60000,z(1),'WS',60002)
