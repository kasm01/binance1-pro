import pytest
from scanner.scalp_dynamic_ammg_shadow_v2 import DynamicAMMG,HOUR,DAY
K=('QNTUSDT','LONG',1,'P1')
def go(m,t,e,**kw):
    a=dict(ev_verified=True,range5=1.,range45=1.,volume5=1.,extension=1.,flow=.2,market_ratio=1.)
    a.update(kw);return m.observe(K,t,e,**a)
def test_negative_base_floor():
    m=DynamicAMMG({K:[-.4]*120},frozen_before_ms=0)
    assert go(m,1,-.01)['reason']=='FINANCIAL_FLOOR'
    assert go(m,2,.06)['state']=='SHADOW_PASS'
def test_current_excluded_and_hour_cache():
    m=DynamicAMMG({K:[.2]*120},frozen_before_ms=0,min_history=2)
    assert go(m,1,10)['prior_n']==0
    go(m,2,10)
    r=go(m,HOUR,.21)
    assert r['threshold']==pytest.approx(.25) and r['prior_n']==2
    assert go(m,HOUR+1,100)['threshold']==r['threshold']
def test_ev_unverified():
    m=DynamicAMMG({K:[.1]*120},frozen_before_ms=0)
    assert go(m,1,.5,ev_verified=False)['reason']=='EV_UNVERIFIED'
def test_no_baseline():
    m=DynamicAMMG({},frozen_before_ms=0)
    assert go(m,1,100)['reason']=='BASELINE_MISSING'
def test_timestamp_and_expiry():
    m=DynamicAMMG({K:[.1]*120},frozen_before_ms=10)
    go(m,10,.1)
    with pytest.raises(ValueError):go(m,10,.1)
    assert go(m,DAY+11,.2)['prior_n']==0
def test_unknown():
    m=DynamicAMMG({K:[.1]*120},frozen_before_ms=0)
    assert go(m,1,1.,range45=0)['reason']=='MARKET_UNKNOWN'
def test_shadow_only():
    m=DynamicAMMG({K:[.1]*120},frozen_before_ms=0)
    assert go(m,1,.5)['order_authorized'] is False
