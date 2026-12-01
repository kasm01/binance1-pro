from scanner.pilot_prearm_shadow_v1 import PreArm
def look():
 return dict(state='LOOKBACK_EVIDENCE',prior_noise_pct=.1,phases=[dict(ret=-.2,flow=-.2,efficiency=-.5)]*3+[dict(ret=.15,flow=.3,efficiency=.5)],flow_delta5=.5,volume_ratio5=1.4,extension5_noise=1.5)
def test_age_gap_reset():
 a=PreArm(0);assert a.update('A','LONG',60000,look())['lead_minutes']==0
 assert a.update('A','LONG',120000,look())['lead_minutes']==1
 assert a.update('A','LONG',240000,look())['lead_minutes']==0
 assert a.update('A','LONG',300000,{'state':'UNVERIFIED'}) is None
 assert a.update('A','LONG',360000,look())['lead_minutes']==0
