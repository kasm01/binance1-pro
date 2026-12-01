"""Research-only profile ranking. No broker or order authority.
Evidence must come from a separately validated, frozen calibration protocol.
"""
from dataclasses import dataclass
from math import isfinite
@dataclass(frozen=True)
class ProfileEvidence:
 profile:str
 predicted_net_roi:float
 tail_probability:float|None
 calibration_n:int
 calibration_days:int
 residual_lower:float
 baseline_rmse:float
 model_rmse:float
 validated:bool=False
def decide(profiles,*,extra_cost=.16,min_n=300,min_days=3,max_tail=.05,min_edge=.05):
 if not all(isfinite(v) and v>=0 for v in (extra_cost,max_tail,min_edge)) or max_tail>1 or min_n<1 or min_days<1:raise ValueError('policy')
 if len({p.profile for p in profiles})!=len(profiles):raise ValueError('duplicate profile')
 records=[]
 for p in profiles:
  reasons=[]
  if p.profile not in ('P1','P2','P3','P4','P5'):raise ValueError('profile')
  if not all(isfinite(v) for v in (p.predicted_net_roi,p.residual_lower,p.baseline_rmse,p.model_rmse)) or min(p.baseline_rmse,p.model_rmse)<0:raise ValueError('invalid evidence')
  if not p.validated:reasons.append('UNVALIDATED')
  if p.calibration_n<min_n or p.calibration_days<min_days:reasons.append('INSUFFICIENT_CALIBRATION')
  if p.model_rmse>=p.baseline_rmse:reasons.append('NO_BASELINE_ADVANTAGE')
  if p.tail_probability is None:reasons.append('TAIL_UNKNOWN')
  elif not isfinite(p.tail_probability) or not 0<=p.tail_probability<=1:raise ValueError('tail probability')
  elif p.tail_probability>max_tail:reasons.append('TAIL_HIGH')
  # Residual lower estimate may only penalize, never improve the prediction.
  edge=p.predicted_net_roi+min(0.,p.residual_lower)-extra_cost
  if edge<min_edge:reasons.append('EDGE_TOO_LOW')
  records.append(dict(profile=p.profile,edge=edge,reasons=reasons))
 eligible=[r for r in records if not r['reasons']]
 winner=max(eligible,key=lambda r:(r['edge'],r['profile'])) if eligible else None
 return dict(state='SHADOW_CANDIDATE' if winner else 'REJECT',selected=winner['profile'] if winner else None,profiles=records,order_authorized=False)
