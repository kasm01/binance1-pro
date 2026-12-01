"""Descriptive four-way movement study and chronological baseline.
No model fit, no signal authority; only aligned, closed public 1m bars."""
import gzip,json
from pathlib import Path
import numpy as np
from scanner.pilot_signal_only_v1 import PILOT
R=Path('research/results');D=R/'pilot_public_1m_30d_20261125'
# For each anchor: use 45 closed bars; forward return is evaluation only.
out=[]
for sym in PILOT:
 p=D/(sym+'.json.gz')
 if not p.exists():continue
 x=json.load(gzip.open(p,'rt'));raw=x['raw'];a=np.array([[float(r[i]) for i in (1,2,3,4,7,10)] for r in raw])
 o,h,l,c,q,b=a.T
 assert np.all(np.isfinite(a)) and np.all(c>0) and np.all(q>=b) and np.all(b>=0)
 ix=np.arange(135,len(c)-15);split=len(c)-15*1440
 ret=lambda n:100*(c[ix]/c[ix-n]-1)
 r15,r30,r45=ret(15),ret(30),ret(45)
 def rolling(z,n):
  k=np.r_[0,np.cumsum(z)];return k[ix+1]-k[ix+1-n]
 flow15=2*rolling(b,15)/np.maximum(rolling(q,15),1e-12)-1
 flow5=2*rolling(b,5)/np.maximum(rolling(q,5),1e-12)-1
 vol5=rolling(q,5)/np.maximum(rolling(q,45)*5/45,1e-12)
 y=100*(c[ix+5]/c[ix]-1)
 for half,mask in [('train',ix<split-15),('test',ix>=split)]:
  for d,sg in [('LONG',1),('SHORT',-1)]:
   # Descriptive classification of earlier direction, not a mandatory filter.
   for mode,context in [('CONTINUATION',sg*r45>=.3),('REVERSAL',sg*r45<=-.3),('NEUTRAL',abs(r45)<.3)]:
    m=mask&context;strong=m&(sg*y>=1)
    def med(v,k):return float(np.median(v[k])) if k.any() else None
    out.append(dict(symbol=sym,half=half,direction=d,mode=mode,n=int(m.sum()),strong=int(strong.sum()),rate=float(strong.sum()/max(m.sum(),1)),strong_ret15=med(sg*r15,strong),strong_ret30=med(sg*r30,strong),strong_flow15=med(sg*flow15,strong),strong_flow5=med(sg*flow5,strong),strong_volume5=med(vol5,strong),base_flow5=med(sg*flow5,m),base_volume5=med(vol5,m)))
 print('ANALYZED',sym,flush=True)
result=dict(rows=out,complete_symbols=len({e['symbol'] for e in out}),notes='Overlapping anchors; future 5m signed return >=1% defines descriptive outcome, not trigger. 45m +/-0.30% defines context; neutral retained. Chronological 15d halves, 15m embargo. No fills or profitability.',order_authorized=False)
(R/'BINANCE1_PILOT_30D_BEHAVIOR_PARTIAL_20261125.json').write_text(json.dumps(result,indent=2))
for half in ('train','test'):
 for d in ('LONG','SHORT'):
  for mode in ('CONTINUATION','REVERSAL','NEUTRAL'):
   rows=[r for r in out if (r['half'],r['direction'],r['mode'])==(half,d,mode)]
   n=sum(r['n'] for r in rows);k=sum(r['strong'] for r in rows)
   print(half,d,mode,n,k,round(100*k/max(n,1),3))
