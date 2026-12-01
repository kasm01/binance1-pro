from scanner.pilot_motion_memory_v1 import *
def test_memory():
 m=MotionMemory();a=m.observe('A','LONG',0,dict(state='DIVERGENCE_CAUTION',cutoff_ms=5000))
 b=m.observe('A','LONG',0,dict(state='EARLY_IMPULSE',cutoff_ms=10000))
 assert a['prior_warnings']==0 and b['prior_warnings']==1
 assert m.observe('A','LONG',0,dict(state='EARLY_IMPULSE',cutoff_ms=10000))['state']=='UNVERIFIED'
 assert m.observe('A','SHORT',0,dict(state='EARLY_IMPULSE',cutoff_ms=10000))['prior_warnings']==0
def test_book_asof():
 a=book_features([[99.99,2]],[[100.01,1]],5000,5100);b=book_features([[99.99,4]],[[100.01,1]],10000,10100)
 assert book_change([a,b],10000,10000,'LONG')['state']=='UNVERIFIED'
 x=book_change([a,b],10000,10200,'LONG');y=book_change([a,b],10000,10200,'SHORT')
 assert x['state']=='BOOK_EVIDENCE' and x['directional_delta5']==-y['directional_delta5']
 assert book_features([[101,1]],[[100,1]],5000,5100) is None
