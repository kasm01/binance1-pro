from scanner.micro_sniper_signal_shadow_v1 import inspect
def test_causal():
 r=[(0,100,1,False),(4000,100.2,1,False),(15000,99,10,True)]
 a=inspect(r,0,15,'LONG',coverage_verified=True)
 assert a['state']=='MICRO_CANDIDATE' and a==inspect(r[:2],0,15,'LONG',coverage_verified=True)
 assert not a['order_authorized'] and not a['telegram_ready']
def test_unverified():
 assert inspect([(0,100,1,False),(4000,101,1,False)],0,15,'LONG')['state']=='UNVERIFIED'
def test_short():
 assert inspect([(0,100,1,True),(4000,99.8,1,True)],0,15,'SHORT',coverage_verified=True)['state']=='MICRO_CANDIDATE'
def test_retrace():
 assert inspect([(0,100,1,False),(1000,101,1,False),(4000,100.1,1,False)],0,15,'LONG',coverage_verified=True)['state']=='NO_CANDIDATE'
