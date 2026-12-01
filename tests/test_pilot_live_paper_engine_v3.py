from scanner.pilot_live_paper_engine_v3 import batch_admissible,MicroObserver,SYMBOLS
def test_admission_age_and_origin():
 src={s:'WS' for s in SYMBOLS}
 assert batch_admissible(60000,63000,src)
 assert not batch_admissible(60000,63001,src)
 assert not batch_admissible(60000,59999,src)
 src[SYMBOLS[0]]='REST';assert not batch_admissible(60000,61000,src)
 src.pop(SYMBOLS[1]);assert not batch_admissible(60000,61000,src)
def test_micro_causal_watermark():
 m=MicroObserver();s=SYMBOLS[0]
 assert not m.add(s,59999,100,1,False,59999)
 assert not m.add(s,60001,100,1,False,60001)
 assert not m.add(s,64000,100.2,1,False,64000)
 a=m.add(s,65000,99,1,True,65000)
 assert len(a)==2
 assert a[0]['state']=='MICRO_CANDIDATE'
 assert a[0]['order_authorized'] is False and a[0]['observation_only']
 assert not m.add(s,65001,99,1,True,65001)
def test_micro_missing_preboundary():
 m=MicroObserver();s=SYMBOLS[0]
 m.add(s,60001,100,1,False,60001)
 assert not m.add(s,65000,101,1,False,65000)
