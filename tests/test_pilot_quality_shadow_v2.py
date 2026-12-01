from scanner.pilot_quality_shadow_v2 import preparation
def look(ret):
 return dict(state='LOOKBACK_EVIDENCE',prior_noise_pct=.1,phases=[dict(ret=ret,flow=-.2,efficiency=-.5)]*3+[dict(ret=.15,flow=.3,efficiency=.5)],flow_delta5=.5,volume_ratio5=1.4,extension5_noise=1.5)
def test_modes():
 assert preparation(look(-.2))['regime']=='REVERSAL'
 assert preparation(look(.2))['regime']=='CONTINUATION'
 assert preparation(look(0))['regime']=='NEUTRAL'
 assert 0<=preparation(look(-.2))['score']<=100
def test_missing():
 assert preparation({'state':'UNVERIFIED'}) is None
