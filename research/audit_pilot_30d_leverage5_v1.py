"""30d closed-bar proxy, no tick-path claims, fixed rules, chronological cooldown."""
import gzip,json,numpy as np
from pathlib import Path
from collections import defaultdict,Counter
R=Path('research/results')
D=R/'pilot_public_1m_30d_20261125'
out=defaultdict(list)
parts=[]
paths={}
from scanner.pilot_profit_management_shadow_v1 import ProfitManagement
from sklearn.ensemble import HistGradientBoostingClassifier
from scanner.adaptive_market_gate_shadow_v1 import intensity_quantile,thresholds
from scanner.pilot_ignition_gate_v2 import classify
clip=lambda x:np.clip(x,0,1)
for path in sorted(D.glob('*.json.gz')):
 sym=path.name.split('.')[0]
 if sym in ('BTCUSDT','ETHUSDT'):continue
 raw=json.load(gzip.open(path,'rt'))['raw']
 t=np.array([int(r[0])+60000 for r in raw]);assert np.all(np.diff(t)==60000)
 o,h,l,c,q,b=np.array([[float(r[k]) for k in (1,2,3,4,7,10)] for r in raw]).T
 paths[sym]=(o,c,t,q,b)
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
  # Same closed-bar preparation state; fixed threshold 50, grace 3, lead 5.
  armed=np.zeros(len(ix),dtype=bool);start=-1;prev=0;weak=0
  for k,(sc,r) in enumerate(zip(score,reg)):
   if not valid[k] or not np.isfinite(sc):start=-1;continue
   if r==0 or (start>=0 and (r!=prev or k-start>=45)):start=-1
   if r==0:continue
   strong=sc>=50
   if not strong and (start<0 or weak>=3 or sc<40):start=-1;continue
   if start<0:start=k;weak=0
   weak=0 if strong else weak+1;prev=r
   armed[k]=strong and k-start>=5
  level=(np.max(np.lib.stride_tricks.sliding_window_view(h,10)[ix-10],axis=1) if sg==1 else np.min(np.lib.stride_tricks.sliding_window_view(l,10)[ix-10],axis=1))
  br=sg*100*(c[ix]/level-1)/den
  pr=ret(5,1)/den
  fd=flow(1)-flow(5,1)
  v1=q[ix]/np.maximum(np.median(np.lib.stride_tricks.sliding_window_view(q,60)[ix-60],axis=1),1e-12)
  ign=np.array([classify(*v) in ('BREAKOUT','REVERSAL_IGNITION','CONTINUATION_IGNITION') for v in zip(ret(1),flow(1),v1,br,pr,fd)])
  X=np.column_stack([ret(n) for n in (1,3,5,15,30,45)]+[flow(n) for n in (1,3,5,15,30,45)]+[score,vol,br,pr,fd,v1,noise])
  r5=window(100*(h/l-1),5)/5;r45=window(100*(h/l-1),45)/45
  parts.append(dict(sym=sym,d=d,X=X,reg=reg,valid=valid & np.isfinite(X).all(1),armed=armed,trigger=trigger,ign=ign,net5=net5,net15=net15,t=t[ix],ix=ix,r5=r5,r45=r45,vol=vol,ext=abs(ret(5))/np.maximum(r45,1e-9),flow=f5))
 print('DONE',sym,flush=True)

records=[];calibration=[]
market=np.median(np.stack([p['r5']/np.maximum(p['r45'],1e-9) for p in parts if p['d']=='LONG']),axis=0)
for d in ('LONG','SHORT'):
 for reg in (-1,1):
  ps=[p for p in parts if p['d']==d]
  masks=[p['valid']&(p['reg']==reg)&(p['ix']>=135)&(p['ix']<135+10*1440-15) for p in ps]
  X=np.concatenate([p['X'][m] for p,m in zip(ps,masks)]);y=np.concatenate([p['net5'][m]>.86 for p,m in zip(ps,masks)])
  model=HistGradientBoostingClassifier(max_iter=45,max_leaf_nodes=15,min_samples_leaf=150,l2_regularization=3,early_stopping=False,random_state=1).fit(X,y)
  for p in ps:
   valid=p['valid']&(p['reg']==reg)
   ids=np.flatnonzero(valid);scores=np.full(len(valid),np.nan);scores[ids]=model.predict_proba(p['X'][ids])[:,1]
   # Independent calibration scores, no fitted training scores used for threshold.
   cal=valid&(p['ix']>=135+10*1440)&(p['ix']<135+15*1440-15)
   a=scores[cal]
   if len(a)<120:continue
   base={q:float(np.quantile(a,q)) for q in (.965,.98,.99,.992,.995)}
   calibration.append(dict(symbol=p['sym'],direction=d,regime=reg,n=len(a),base=base))
   test=valid&(p['ix']>=135+15*1440)
   for i in np.flatnonzero(test & p['armed'] & (p['trigger']|p['ign'])):
    hour=p['t'][i]//3600000*3600000
    hist=scores[(p['t']>=hour-86400000)&(p['t']<hour)]
    quant,phase=intensity_quantile(p['r5'][i],p['r45'][i],p['vol'][i],p['ext'][i],p['flow'][i],market[i])
    _,dynamic=thresholds(a,hist,quant)
    records.append(dict(t=int(p['t'][i]),idx=int(p['ix'][i]),noise=float(p['X'][i,-1]),ratio=float(scores[i]/max(dynamic,1e-9)),symbol=p['sym'],direction=d,regime=reg,trigger=bool(p['trigger'][i]),ign=bool(p['ign'][i]),fixed=bool(scores[i]>=base[.965]),dynamic=bool(scores[i]>=dynamic),net5=float(p['net5'][i]),net15=float(p['net15'][i])))
  print('MODEL',d,reg,len(records),flush=True)


from scanner.pilot_correlation_risk_shadow_v1 import correlation,conflict
from scanner.pilot_flow_exit_shadow_v1 import failed
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
syms=sorted(paths);indices={s:i for i,s in enumerate(syms)}
ref=paths[syms[0]][2];assert all(np.array_equal(paths[s][2],ref) for s in syms)
# Align to UTC 5m boundary; only completed bars before candidate timestamp.
ids=np.flatnonzero(ref%300000==0)
ct=ref[ids[1:]]
ret=np.array([np.diff(np.log(paths[s][1][ids])) for s in syms])
matrices={}
def corr_at(t):
 i=int(np.searchsorted(ct,t,side='right'))
 if i not in matrices:matrices[i]=correlation(ret,i)
 return matrices[i]
def run(pool,lev,adaptive,flow_exit,corr_limit,cost,price_equivalent=False):
 active=[];accepted=[];reject=Counter()
 for e in sorted(pool,key=lambda e:(e['t'],-e['ratio'],e['symbol'],e['direction'])):
  now=e['t'];active=[v for v in active if v['exit_t']>=now]
  if any(v['symbol']==e['symbol'] for v in active):reject['SYMBOL']+=1;continue
  if sum(v['direction']==e['direction'] for v in active)>=4:reject['SIDE']+=1;continue
  if corr_limit:
   z=conflict(corr_at(now),indices,e,active,corr_limit)
   if z is None:reject['CORR_UNKNOWN']+=1;continue
   if z:reject['CORR']+=1;continue
  o,c,t,q,b=paths[e['symbol']];i=e['idx'];sg=1 if e['direction']=='LONG' else -1;entry=o[i+1]
  m=TickProfit(lev,e['noise'],adaptive,0,2,300 if e['regime']==1 else 900)
  if price_equivalent:
   refm=TickProfit(2,e['noise'],adaptive,0,2,300 if e['regime']==1 else 900)
   m.levels=tuple((a*lev/2,g*lev/2) for a,g in refm.levels);m.stop=2*lev/2
  for k in range(1,16):
   roi=sg*100*lev*(c[i+k]/entry-1);reason=m.update(60*k,roi)
   if not reason and flow_exit and k>=2:
    q2=sum(q[i+k-1:i+k+1]);f=sg*(2*sum(b[i+k-1:i+k+1])/q2-1) if q2>0 else float('nan')
    mom=sg*100*(c[i+k]/c[i+k-2]-1)
    if failed(k,roi*2/lev if price_equivalent else roi,m.peak*2/lev if price_equivalent else m.peak,m.levels[0][0]*2/lev if price_equivalent else m.levels[0][0],f,mom,e['noise']):reason='FLOW_FAILURE'
   if reason:
    v=sg*100*lev*(o[i+k+1]/entry-1)-cost*lev
    a=dict(e,roi=v,exit_t=int(t[i+k]),duration=k,reason=reason)
    accepted.append(a);active.append(a);break
 return accepted,reject
report=[]
pool=[e for e in records if e['dynamic'] and e['ign']]

for lev,equiv in ((2,False),(3,False),(5,False),(5,True)):
 for adaptive,flow_exit,corr_limit in ((False,False,0),(True,False,0),(True,True,.5)):
  for cost in (.14,.22):
   a,reject=run(pool,lev,adaptive,flow_exit,corr_limit,cost,equiv)
   v=np.array([e['roi'] for e in a]);n=len(a)
   z=dict(lev=lev,equivalent=equiv,adaptive=adaptive,flow_exit=flow_exit,corr=corr_limit,cost=cost,n=n,wins=int((v>0).sum()),losses=int((v<=0).sum()),mean=float(v.mean()),worst=float(v.min()),avgwin=float(v[v>0].mean()),avgloss=float(v[v<=0].mean()),duration=float(np.median([e['duration'] for e in a])),max30=max(Counter(e['t']//1800000 for e in a).values()),reasons=dict(Counter(e['reason'] for e in a)))
   report.append(z);print(z,flush=True)
(R/'BINANCE1_PILOT_30D_LEVERAGE5_20261125.json').write_text(json.dumps(dict(rows=report,notes='Same historical integrated model and closed-minute next-open exit proxy; 5x native or exact 2x price-equivalent levels including stop and flow threshold; no capital/liquidation simulation or live authority.'),indent=2))
