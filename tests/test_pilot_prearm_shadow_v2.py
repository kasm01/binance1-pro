from scanner.pilot_prearm_shadow_v2 import PreArm
from unittest.mock import patch
def test_grace():
 a=PreArm(50,grace=2)
 with patch('scanner.pilot_prearm_shadow_v2.preparation',side_effect=[dict(score=s,regime='REVERSAL') for s in (55,45,45,55,45,45,45,55)]):
  r=[a.update('A','LONG',60000*i,{}) for i in range(1,9)]
 assert r[1]['state']=='TEMPORARY_WEAKNESS' and r[3]['lead_minutes']==3
 assert r[6] is None and r[7]['lead_minutes']==0
def test_gap_and_regime():
 a=PreArm(50)
 with patch('scanner.pilot_prearm_shadow_v2.preparation',side_effect=[dict(score=60,regime=s) for s in ('REVERSAL','CONTINUATION','CONTINUATION')]):
  assert a.update('A','LONG',60000,{})['lead_minutes']==0
  assert a.update('A','LONG',120000,{})['lead_minutes']==0
  assert a.update('A','LONG',240000,{})['lead_minutes']==0
