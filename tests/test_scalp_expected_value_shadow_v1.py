from scanner.scalp_expected_value_shadow_v1 import decide,ProfileEvidence
from dataclasses import replace
import pytest
def base():return ProfileEvidence('P1',.6,.01,500,4,-.1,.8,.7,True)
def test_candidate_no_authority():
 r=decide([base()]);assert r['state']=='SHADOW_CANDIDATE' and r['selected']=='P1' and r['order_authorized'] is False
@pytest.mark.parametrize('kw,reason',[(dict(validated=False),'UNVALIDATED'),(dict(tail_probability=None),'TAIL_UNKNOWN'),(dict(tail_probability=.2),'TAIL_HIGH'),(dict(model_rmse=.8),'NO_BASELINE_ADVANTAGE'),(dict(calibration_days=1),'INSUFFICIENT_CALIBRATION'),(dict(predicted_net_roi=.2),'EDGE_TOO_LOW')])
def test_reject(kw,reason):
 r=decide([replace(base(),**kw)]);assert r['state']=='REJECT' and reason in r['profiles'][0]['reasons']
def test_cost_and_rank():
 r=decide([base(),replace(base(),profile='P2',predicted_net_roi=.8,residual_lower=-.4)])
 assert r['selected']=='P1'
def test_nan():
 with pytest.raises(ValueError):decide([replace(base(),tail_probability=float('nan'))])
