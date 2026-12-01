from concurrent.futures import ThreadPoolExecutor
import pytest
from scanner.pilot_paper_lifecycle_v1 import PaperBook
from scanner.pilot_model_package_v1 import ModelPackage,FEATURES
def reserve(b,i,s,d='LONG'):return b.reserve(i,s,d,1,.2,1000,1000)
def test_models():
 m=ModelPackage();assert len(m.models)==4 and len(m.cal)==40
 for s,d,r in m.cal:
  x=m.score(s,d,r,dict.fromkeys(FEATURES,.1),.99,[])
  assert 0<=x['score']<=1 and not x['order_authorized']
def test_race():
 b=PaperBook()
 with ThreadPoolExecutor(2) as e:
  r=list(e.map(lambda d:reserve(b,d,'INJUSDT',d),['LONG','SHORT']))
 assert sorted(r)==['RESERVED','SYMBOL_BUSY']
def test_slots():
 b=PaperBook()
 for i,s in enumerate(b.cfg['symbols'][:8]):assert reserve(b,str(i),s,'LONG' if i<4 else 'SHORT')=='RESERVED'
 assert len(b.positions)==8
 assert reserve(b,'9',b.cfg['symbols'][8])=='SIDE_CAP'
def test_lifecycle():
 b=PaperBook();assert reserve(b,'x','INJUSDT')=='RESERVED';b.submit('x');b.fill_open('x',100,1001)
 assert b.tick('x',99,1002)=='STOP'
 assert reserve(b,'y','INJUSDT','SHORT')=='SYMBOL_BUSY'
 with pytest.raises(ValueError):b.fill_close('x',99,1002)
 assert b.fill_close('x',98.9,1003)['pnl']<0
 assert reserve(b,'x','INJUSDT')=='DUPLICATE'
 assert reserve(b,'y','INJUSDT','SHORT')=='RESERVED'
def test_stale():
 b=PaperBook();assert b.reserve('x','INJUSDT','LONG',1,.2,5000,0)=='INVALID'
def test_lock():
 b=PaperBook();reserve(b,'x','INJUSDT');b.submit('x');b.fill_open('x',100,1001)
 assert b.tick('x',101,2000) is None
 assert b.tick('x',100.8,2100)=='LOCK'
