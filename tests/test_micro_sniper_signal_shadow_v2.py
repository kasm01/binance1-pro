import pytest
from scanner.micro_sniper_signal_shadow_v2 import MicroSniper
def ctx(t=0,reg=1):return dict(close_ms=t,regime=reg,features=dict(prep_score=60,noise=1.,ret5=.1))
def rows(t=0):return [(t+100,100,1,False),(t+200,100.2,2,False)]
def go(m,s,t=0,r=None,c=None,verified=True):
 return m.observe('QNTUSDT','LONG',t,s,rows(t) if r is None else r,ctx(t) if c is None else c,observed_ms=t+s*1000,coverage_verified=verified)
def test_all_cuts_and_first():
 m=MicroSniper();a=[go(m,s) for s in (5,10,15,20,30,36)]
 assert a[0]['first_candidate'] and all(x['candidate'] for x in a)
 assert sum(x['first_candidate'] for x in a)==1 and a[-1]['phase']=='EXPANSION'
def test_regime_flip_keeps_origin():
 m=MicroSniper()
 for s in (5,10,15,20,30,36):go(m,s)
 a=go(m,5,60000,c=ctx(60000,-1))
 assert a['origin_ms']==5000 and a['phase']=='EXPANSION'
def test_neutral_observed():
 assert go(MicroSniper(),5,c=ctx(reg=0))['candidate']
def test_gap_resets():
 m=MicroSniper();go(m,5);a=go(m,15)
 assert a['origin_ms']==15000
def test_missing_context():
 assert go(MicroSniper(),5,c=ctx(60000))['state']=='UNVERIFIED'
def test_duplicate():
 m=MicroSniper();go(m,5)
 with pytest.raises(ValueError):go(m,5)
def test_unverified():
 assert go(MicroSniper(),5,verified=False)['candidate'] is False
def test_no_authority():
 assert go(MicroSniper(),5)['order_authorized'] is False
def test_exhaustion_recovery():
 m=MicroSniper();go(m,5)
 c=ctx();c['features']['ret5']=4.
 assert go(m,10,c=c)['phase']=='EXHAUSTION'
 quiet=[(100,100,1,False),(200,100.01,1,True)]
 assert go(m,15,r=quiet)['phase']=='EXHAUSTION'
 assert go(m,20,r=quiet)['phase']=='PRE_ARM'
 assert go(m,30)['phase']=='IGNITION'
