"""Causal disjoint-window flow dynamics; public trade proxy, no order authority."""
import math
FEATURES=('prints','notional','flow_first','flow_second','flow_delta','ret_first','ret_second','ret_delta','last_flow','last_ret','last_age_ms','efficiency')
def dynamics(rows,start,cut,direction):
 if direction not in ('LONG','SHORT') or cut<=start:return None
 a=[r for r in rows if start<=r[1]<cut]
 if len(a)<4 or any(y[0]!=x[0]+1 or y[1]<x[1] for x,y in zip(a,a[1:])):return None
 if any(type(r[4]) is not bool or not all(math.isfinite(v) and v>0 for v in r[2:4]) for r in a):return None
 sg=1 if direction=='LONG' else -1
 mid=(start+cut)//2
 b=[r for r in a if r[1]<mid];c=[r for r in a if r[1]>=mid]
 if len(b)<2 or len(c)<2:return None
 def calc(v):
  n=sum(r[2]*r[3] for r in v)
  return sg*sum(r[2]*r[3]*(-1 if r[4] else 1) for r in v)/n,sg*100*(v[-1][2]/v[0][2]-1)
 f1,r1=calc(b);f2,r2=calc(c)
 tail=[r for r in a if r[1]>=cut-500]
 if len(tail)<2:return None
 ft,rt=calc(tail)
 travel=sum(abs(y[2]-x[2]) for x,y in zip(a,a[1:]))
 eff=sg*(a[-1][2]-a[0][2])/max(travel,1e-12)
 return dict(zip(FEATURES,[len(a),sum(r[2]*r[3] for r in a),f1,f2,f2-f1,r1,r2,r2-r1,ft,rt,cut-a[-1][1],eff]))
