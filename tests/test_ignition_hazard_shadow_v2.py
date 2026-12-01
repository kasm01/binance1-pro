from scanner.ignition_hazard_shadow_v2 import IgnitionHazard
def c(t,d='LONG',flow=.5,ret=.2):
 return dict(state='MICRO_CANDIDATE',close_ms=t,direction=d,flow=flow,ret_pct=ret,price=10)
def l(t,ext=1,r3=.2,r1=.1):
 return dict(state='LOOKBACK_EVIDENCE',close_ms=t//60000*60000,extension5_noise=ext,recent3={'ret':r3},last1={'ret':r1},prior_noise_pct=.2)
def test_episode():
 g=IgnitionHazard()
 assert g.observe('A',c(5000),l(5000))['state']=='ORIGIN_UNVERIFIED'
 assert g.observe('A',c(65000),l(65000))['state']=='REPEAT_CAUTION'
 assert g.observe('A',c(125000),l(125000,4))['state']=='EXTENSION_CAUTION'
 assert g.observe('A',c(185000,'SHORT'),l(185000,r3=-.3))['state']=='REVERSAL_SHADOW'
 assert g.observe('A',c(245000,'SHORT'),l(245000,r3=-.3,r1=-.1))['state']=='REIGNITION_SHADOW'
def test_stale_and_duplicate():
 g=IgnitionHazard()
 assert g.observe('A',c(65000),l(5000))['state']=='UNVERIFIED'
 a=g.observe('A',c(65000),l(65000));assert not a['order_authorized'] and not a['telegram_ready']
 assert g.observe('A',c(65000),l(65000))['state']=='UNVERIFIED'
def test_opposite_weak():
 g=IgnitionHazard();g.observe('A',c(5000),l(5000))
 assert g.observe('A',c(65000,'SHORT',flow=.25),l(65000,r3=-1))['state']=='REVERSAL_PENDING'
 assert g.observe('A',c(125000),l(125000))['state']=='REPEAT_CAUTION'
