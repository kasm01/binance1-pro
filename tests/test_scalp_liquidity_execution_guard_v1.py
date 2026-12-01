from scanner.scalp_liquidity_execution_guard_v1 import depth_guard,trade_pressure
def book(**kw):
 a=dict(direction='LONG',quantity=1,now_ms=1000,book_ms=900,sequence_verified=True)
 a.update(kw)
 return depth_guard([(99.98,2),(99.9,3)],[(100.02,2),(100.1,3)],**a)
def test_pass():
 r=book();assert r['state']=='SHADOW_PASS' and r['order_authorized'] is False
def test_depth():
 assert book(quantity=10)['reason']=='DEPTH_INSUFFICIENT'
def test_stale():
 assert book(book_ms=0)['reason']=='STALE_OR_INVALID'
def test_sequence():
 assert book(sequence_verified=False)['reason']=='BOOK_UNVERIFIED'
def test_impact():
 assert book(quantity=5,max_roundtrip_impact_pct=.1)['reason']=='IMPACT_HIGH'
def test_causal():
 r=trade_pressure([(1,100,100,1,False),(2,200,101,1,False),(3,300,1,100,True)],300,'LONG',True)
 assert r['prints']==2 and r['directional_flow']==1 and r['spread'] is None
def test_gap():
 assert trade_pressure([(1,100,100,1,False),(3,200,101,1,False)],300,'LONG',True)['state']=='UNVERIFIED'
