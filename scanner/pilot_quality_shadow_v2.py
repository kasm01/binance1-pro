"""Research-only preparation evidence, separate continuation/reversal profiles."""
from math import isfinite
from scanner.pilot_quality_shadow_v1 import score as score_v1
def preparation(look):
 if look.get('state')!='LOOKBACK_EVIDENCE':return None
 p=look['phases'];noise=look['prior_noise_pct']
 if not isfinite(noise) or noise<=0:return None
 def clip(x):return min(1.,max(0.,x))
 # Direction is already normalized by lookback. Use closed candles only.
 prior=sum(a['ret'] for a in p[:3]);recent=p[3]
 regime='CONTINUATION' if prior>=noise else 'REVERSAL' if prior<=-noise else 'NEUTRAL'
 flow=clip((recent['flow']+.2)/.6)
 acceleration=clip((look['flow_delta5']+.2)/.6)
 volume=clip(look['volume_ratio5']/2)
 timing=clip(1-max(0,look['extension5_noise']-1)/3)
 if regime=='CONTINUATION':
  structure=.5*clip((p[2]['efficiency']+1)/2)+.5*clip((recent['efficiency']+1)/2)
 elif regime=='REVERSAL':
  structure=.5*clip((recent['flow']-p[2]['flow']+.2)/.8)+.5*clip((recent['ret']/noise+1)/3)
 else:
  structure=.5*clip((recent['efficiency']+1)/2)+.5*clip((recent['ret']/noise+1)/3)
 return dict(regime=regime,score=100*(.30*structure+.20*flow+.20*acceleration+.15*volume+.15*timing))
def score(q,look,weight=.3):
 a=score_v1(q);b=preparation(look)
 if a is None or b is None:return None
 return (1-weight)*a+weight*b['score']
