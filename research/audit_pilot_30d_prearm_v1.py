"""30d closed-bar proxy, no tick-path claims, fixed rules, chronological cooldown."""
import gzip,json,numpy as np
from pathlib import Path
from collections import defaultdict,Counter
R=Path('research/results')
D=R/'pilot_public_1m_30d_20261125'
out=defaultdict(list)
clip=lambda x:np.clip(x,0,1)
for path in sorted(D.glob('*.json.gz')):
 sym=path.name.split('.')[0]
 if sym in ('BTCUSDT','ETHUSDT'):continue
 raw=json.load(gzip.open(path,'rt'))['raw']
 t=np.array([int(r[0])+60000 for r in raw]);assert np.all(np.diff(t)==60000)
 o,h,l,c,q,b=np.array([[float(r[k]) for k in (1,2,3,4,7,10)] for r in raw]).T
 ix=np.arange(89,len(t)-15)
 def window(a,n,off=0):
  z=np.r_[0,np.cumsum(a)];return z[ix+1-off]-z[ix+1-off-n]
 noise=np.median(np.lib.stride_tricks.sliding_window_view(100*(h/l-1),40)[ix-44],axis=1)
 vol=window(q,5)/5/np.median(np.lib.stride_tricks.sliding_window_view(q,40)[ix-44],axis=1)
 valid=np.lib.stride_tricks.sliding_window_view((q>0)&(b>=0)&(b<=q)&(o>0)&(c>0)&(l>0)&(h>=np.maximum(o,c))&(l<=np.minimum(o,c)),45)[ix-44].all(1)&(noise>0)
 for d,sg in [('LONG',1),('SHORT',-1)]:
  ret=lambda n,off=0:sg*100*(c[ix-off]/o[ix-off-n+1]-1)
  flow=lambda n,off=0:sg*(2*np.divide(window(b,n,off),window(q,n,off),out=np.full(len(ix),np.nan),where=window(q,n,off)>0)-1)
  r5=ret(5);f5=flow(5);f10=flow(10,5)
  prior=ret(15,30)+ret(15,15)+ret(10,5)
  reg=np.where(prior>=noise,1,np.where(prior<=-noise,-1,0))
  # Exact section efficiency includes open-to-close first increment.
  def efficiency(n,off):
   z=np.lib.stride_tricks.sliding_window_view(c,n)[ix-off-n+1]
   first=sg*100*(z[:,0]/o[ix-off-n+1]-1)
   inc=sg*100*(z[:,1:]/z[:,:-1]-1)
   return (first+inc.sum(1))/np.maximum(abs(first)+abs(inc).sum(1),1e-12)
  den=np.maximum(noise,1e-9)
  structure=np.where(reg==1,.5*clip((efficiency(10,5)+1)/2)+.5*clip((efficiency(5,0)+1)/2),.5*clip((f5-f10+.2)/.8)+.5*clip((r5/den+1)/3))
  score=100*(.3*structure+.2*clip((f5+.2)/.6)+.2*clip((f5-flow(5,5)+.2)/.6)+.15*clip(vol/2)+.15*clip(1-np.maximum(0,r5/den-1)/3))
  # Ignition is closed 1m proxy; not original 5–36s micro gate.
  trigger=(ret(1)>=.15)&(flow(1)>=.2)&(q[ix]/np.median(np.lib.stride_tricks.sliding_window_view(q,60)[ix-60],axis=1)>=1.5)
  # next open then 5/15m close; no intrabar lock assumptions
  entry=o[ix+1];net5=sg*100*(c[ix+5]/entry-1)-.14;net15=sg*100*(c[ix+15]/entry-1)-.14
  for th in (40,50,55):
   for grace in (0,3):
    start=-1;prev=0;weak=0
    for k,(s,r) in enumerate(zip(score,reg)):
     if not valid[k] or not np.isfinite(s):start=-1;continue
     if r==0 or (start>=0 and (r!=prev or k-start>=45)):start=-1
     if r==0:continue
     strong=s>=th
     if not strong and (start<0 or weak>=grace or s<th-10):start=-1;continue
     if start<0:start=k;weak=0
     weak=0 if strong else weak+1;prev=r
     if ix[k]<135 or not strong or not trigger[k]:continue
     for lead in (5,15,30):
      if k-start>=lead:out[th,grace,lead].append((int(t[ix[k]]),sym,d,float(net5[k]),float(net15[k])))
 print('DONE',sym,flush=True)
report=[]
for k,a in sorted(out.items()):
 # 15 minute fixed holding; capacity and symbol reservation; ties lexical.
 active=[];accepted=[]
 for e in sorted(a):
  tm,s,d,*_=e;active=[v for v in active if v[0]+900000>tm]
  if any(v[1]==s for v in active) or sum(v[2]==d for v in active)>=4:continue
  active.append(e);accepted.append(e)
 for split in ('first','last'):
  # global chronological split at fixed dataset midpoint
  mid=int(t[0])+135*60000+15*86400000
  b=[e for e in accepted if (e[0]<mid)==(split=='first')]
  f=np.array([e[3:] for e in b]);bins=Counter(e[0]//1800000 for e in b)
  z=dict(threshold=k[0],grace=k[1],lead=k[2],split=split,n=len(b),net5=float(f[:,0].mean()) if len(b) else None,net15=float(f[:,1].mean()) if len(b) else None,win15=float((f[:,1]>0).mean()) if len(b) else None,max_30m=max(bins.values(),default=0),active_30m=len(bins),days=len(set(e[0]//86400000 for e in b)))
  report.append(z);print(z,flush=True)
(R/'BINANCE1_PILOT_30D_PREARM_20261125.json').write_text(json.dumps(dict(rows=report,notes='Historical closed 1m ignition proxy, next open and fixed 5/15m close returns net 0.14% notional cost, no tick lock, fixed 15m capacity, chronological split descriptive not pristine holdout; no orders.'),indent=2))
