"""Pure threshold/cut ablation. Research only; no routing."""
from math import isfinite
from scanner.micro_sniper_signal_shadow_v1 import inspect
OLD_CUTS=(5,10,15,20,30,36)
CUTS=(1,2,3)+OLD_CUTS
PROFILES={'BASE':(.10,.20,OLD_CUTS),'BASE_FAST':(.10,.20,CUTS),'ULTRA_EARLY':(.025,.30,CUTS),'EARLY':(.05,.25,CUTS),'BALANCED':(.075,.20,CUTS)}
def geometry(rows,t,sec,coverage_verified=False):
 # Reuse exact V1 geometry by translating early cut to 5s without changing prefix.
 if sec not in CUTS or not coverage_verified:return None
 shift=(5-sec)*1000 if sec<5 else 0
 # V1's start filter would otherwise remove early prints; map timestamps
 # by stretching the entire prefix for the early cuts.
 rr=rows if not shift else [(t+(r[0]-t)*5/sec,*r[1:]) for r in rows]
 cut=5 if shift else sec
 out={d:inspect(rr,t,cut,d,coverage_verified=True) for d in ('LONG','SHORT')}
 return out
def passes(m,ret,flow):
 return 'flow' in m and m['ret_pct']>=ret and m['flow']>=flow and m['body']>=.15 and m['retrace']<=.50 and m['quality']>=.52
