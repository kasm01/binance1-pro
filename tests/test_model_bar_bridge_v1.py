import pytest
from scanner.model_bar_bridge_v1 import ModelBarBridge,MS
def rows(n=180):
 return [[i*MS,10,11,9,10,100,(i+1)*MS-1,1000,20,50,500,0] for i in range(n)]
def event(i):
 return {'s':'AVAXUSDT','k':dict(s='AVAXUSDT',i='1m',x=True,t=i*MS,T=(i+1)*MS-1,o='10',h='11',l='9',c='10',v='100',q='1000',n=20,V='50',Q='500',B='0')}
def test_bootstrap_ws_parity():
 b=ModelBarBridge(['AVAXUSDT']);assert b.bootstrap('AVAXUSDT',rows(),180*MS)
 assert b.update_ws('AVAXUSDT',event(180),181*MS)=='CLOSED_ACCEPTED'
 raw,watch=b.snapshot('AVAXUSDT')
 assert len(raw)==len(watch)==180 and int(raw[-1][8])==20
 assert float(raw[-1][9])==50 and float(raw[-1][10])==watch[-1]['taker_buy_quote_volume']
def test_missing_no_zero_fill():
 b=ModelBarBridge(['AVAXUSDT']);assert b.bootstrap('AVAXUSDT',rows(),180*MS)
 e=event(180);del e['k']['n']
 assert b.update_ws('AVAXUSDT',e,181*MS)=='MODEL_RAW_INVALID'
 with pytest.raises(ValueError):b.snapshot('AVAXUSDT')
def test_gap_fail_closed():
 b=ModelBarBridge(['AVAXUSDT']);assert b.bootstrap('AVAXUSDT',rows(),180*MS)
 assert b.update_ws('AVAXUSDT',event(181),182*MS)=='GAP_BLOCKED'
 with pytest.raises(ValueError):b.snapshot('AVAXUSDT')
def test_partial_no_update():
 b=ModelBarBridge(['AVAXUSDT']);assert b.bootstrap('AVAXUSDT',rows(),180*MS)
 e=event(180);e['k']['x']=False
 assert b.update_ws('AVAXUSDT',e,180*MS)=='PARTIAL_IGNORED'
 assert int(b.snapshot('AVAXUSDT')[0][-1][0])==179*MS
