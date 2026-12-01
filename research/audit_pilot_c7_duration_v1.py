"""30d closed-bar proxy, no tick-path claims, fixed rules, chronological cooldown."""
import gzip,json,numpy as np
from pathlib import Path
from collections import defaultdict,Counter
R=Path('research/results')
D=R/'pilot_public_1m_30d_20261125'
out=defaultdict(list)
parts=[]
from scanner.pilot_runtime_features_v1 import features
from scanner.pilot_model_package_v1 import ModelPackage,FEATURES
from scanner.pilot_paper_lifecycle_v1 import PaperBook
package=ModelPackage();parity=[]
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
  for k in np.linspace(0,len(ix)-1,60,dtype=int):
   if not valid[k] or not np.isfinite(X[k]).all():continue
   j=ix[k]
   try:z=features(raw[j-60:j+1],d,int(t[j]))
   except ValueError:continue
   err=float(np.max(np.abs(np.array(list(z['features'].values()))-X[k])))
   parity.append(err)
   assert np.allclose(list(z['features'].values()),X[k],rtol=1e-7,atol=1e-7) and z['regime']==reg[k],(sym,d,j,err)
  parts.append(dict(sym=sym,d=d,X=X,reg=reg,valid=valid & np.isfinite(X).all(1),armed=armed,trigger=trigger,ign=ign,net5=net5,net15=net15,t=t[ix],ix=ix,r5=r5,r45=r45,vol=vol,ext=abs(ret(5))/np.maximum(r45,1e-9),flow=f5))
 print('DONE',sym,flush=True)

records=[];calibration=[]
market=np.median(np.stack([p['r5']/np.maximum(p['r45'],1e-9) for p in parts if p['d']=='LONG']),axis=0)
for d in ('LONG','SHORT'):
 for reg in (-1,1):
  ps=[p for p in parts if p['d']==d]
  masks=[p['valid']&(p['reg']==reg)&(p['ix']>=135)&(p['ix']<135+10*1440-15) for p in ps]
  X=np.concatenate([p['X'][m] for p,m in zip(ps,masks)]);y=np.concatenate([p['net5'][m]>.86 for p,m in zip(ps,masks)])
  model=package.models[d,reg]
  for p in ps:
   valid=p['valid']&(p['reg']==reg)
   ids=np.flatnonzero(valid);scores=np.full(len(valid),np.nan);scores[ids]=model.predict_proba(p['X'][ids])[:,1]
   # Independent calibration scores, no fitted training scores used for threshold.
   cal=valid&(p['ix']>=135+10*1440)&(p['ix']<135+15*1440-15)
   a=scores[cal]
   if len(a)<120:continue
   base=package.cal[p['sym'],d,reg]
   assert all(abs(base[q]-float(np.quantile(a,q)))<1e-12 for q in base)
   calibration.append(dict(symbol=p['sym'],direction=d,regime=reg,n=len(a),base=base))
   test=valid&(p['ix']>=135+15*1440)
   for i in np.flatnonzero(test & p['armed'] & (p['trigger']|p['ign'])):
    hour=p['t'][i]//3600000*3600000
    hist=scores[(p['t']>=hour-86400000)&(p['t']<hour)]
    quant,phase=intensity_quantile(p['r5'][i],p['r45'][i],p['vol'][i],p['ext'][i],p['flow'][i],market[i])
    z=package.score(p['sym'],d,reg,dict(zip(FEATURES,p['X'][i])),quant,hist[np.isfinite(hist)])
    dynamic=z['threshold']
    assert abs(z['score']-scores[i])<1e-12
    records.append(dict(t=int(p['t'][i]),idx=int(p['ix'][i]),noise=float(p['X'][i,-1]),ratio=float(scores[i]/max(dynamic,1e-9)),symbol=p['sym'],direction=d,regime=reg,trigger=bool(p['trigger'][i]),ign=bool(p['ign'][i]),fixed=bool(scores[i]>=base[.965]),dynamic=bool(scores[i]>=dynamic),net5=float(p['net5'][i]),net15=float(p['net15'][i])))
  print('MODEL',d,reg,len(records),flush=True)



print('PARITY',len(parity),max(parity),flush=True)
pool=[e for e in records if e['dynamic'] and e['ign']]
from scanner.pilot_correlation_risk_shadow_v1 import correlation
syms=sorted(paths);indices={s:i for i,s in enumerate(syms)}
ref=paths[syms[0]][2];assert all(np.array_equal(ref,paths[s][2]) for s in syms)
ids=np.flatnonzero(ref%300000==0);ct=ref[ids[1:]]
returns=np.array([np.diff(np.log(paths[s][1][ids])) for s in syms])

results=[];details={}
for mode,cont,rev in [('BASE',5,15),('FIX3',3,15),('FIX4',4,15),('FIX7',7,15),('FIX10',10,15),('FIX15',15,15),('EXT7',5,15),('EXT10',5,15),('STALL2',5,15),('STALL3',5,15),('STALL4',5,15)]:
 b=PaperBook();closed=[];reject=Counter();peak=2000.;dd=0.;maxslots=0;bytime=defaultdict(list)
 for e in pool:bytime[e['idx']].append(e)
 # At bar close, mark all positions, then process close signals; next-open fill timestamp +1ms proxy.
 # Entries also fill at next open. Same-symbol exit at this boundary blocks immediate reentry.
 for i in range(min(bytime),min(max(bytime)+17,len(ref)-1)):
  now=int(ref[i]);blocked=set()
  # Refresh all marks before any close updates portfolio equity.
  for p in b.positions.values():p.mark=float(paths[p.symbol][1][i])
  for p in list(b.positions.values()):
   o,c,t,q,buy=paths[p.symbol]
   age=round((now-p.opened_ms)/60000)
   sg=1 if p.direction=='LONG' else -1
   roi=sg*200*(c[i]/p.price-1)
   flow=sg*(2*buy[i-1:i+1].sum()/max(q[i-1:i+1].sum(),1e-12)-1)
   mom=sg*100*(c[i]/c[i-2]-1)
   # At the normal deadline, extend only when current flow, momentum and
   # ROI support continuation; hard maximum remains bounded.
   if mode.startswith('EXT') and p.regime==1 and age==5 and roi>=.28 and flow>=.2 and mom>=.25*p.noise:
    p.manager.horizon=(7 if mode=='EXT7' else 10)*60-.001
   reason=b.tick(p.id,float(c[i]),now)
   if not reason and mode.startswith('STALL') and p.regime==1 and age>=int(mode[-1]) and p.manager.peak<p.manager.levels[0][0] and roi<=.28 and flow<=0 and mom<=0:
    p.state='EXIT_PENDING';p.reason=reason='STALL'

   if reason:
    blocked.add(p.symbol)
    n=p.notional;z=b.fill_close(p.id,float(o[i+1]),now+1);z.update(symbol=p.symbol,direction=p.direction,roi=z['pnl']/n*200,duration=round((now-p.opened_ms)/60000),regime=p.regime,peak_roi=p.manager.peak)
    closed.append(z)
  # Next-open marks are known at the simulated admission boundary.
  for p in b.positions.values():p.mark=float(paths[p.symbol][0][i+1])
  for e in sorted(bytime.get(i,[]),key=lambda v:(-v['ratio'],v['symbol'],v['direction'])):
   if e['symbol'] in blocked:reject['SAME_BOUNDARY_EXIT']+=1;continue
   matrix=None
   id=f"{now}:{e['symbol']}:{e['direction']}"
   z=b.reserve(id,e['symbol'],e['direction'],e['regime'],e['noise'],now+1,now,matrix,indices)
   if z!='RESERVED':reject[z]+=1;continue
   b.submit(id);b.fill_open(id,float(paths[e['symbol']][0][i+1]),now+1)
   # +1ms is a sequencing marker, not an additional bar of holding time.
   b.positions[id].manager.horizon=(cont if e['regime']==1 else rev)*60-.001
  maxslots=max(maxslots,len(b.positions));eq=b.equity();peak=max(peak,eq);dd=min(dd,eq/peak-1)
 result=dict(mode=mode,cont=cont,rev=rev,candidates=len(pool),closed=len(closed),open=len(b.positions),wins=sum(x['pnl']>0 for x in closed),losses=sum(x['pnl']<=0 for x in closed),equity=b.equity(),realized=b.cash-2000,max_dd_pct=100*dd,maxslots=maxslots,reject=dict(reject),mean_roi=float(np.mean([x['roi'] for x in closed])),parity_n=len(parity),parity_max=max(parity),reasons=dict(Counter(x['reason'] for x in closed)),worst_roi=min(x['roi'] for x in closed),time_pnl=sum(x['pnl'] for x in closed if x['reason']=='TIME'),time_wins=sum(x['pnl']>0 for x in closed if x['reason']=='TIME'))

 results.append(result);details[mode]=closed;print('RESULT',result,flush=True)
(R/'BINANCE1_PILOT_C7_DURATION_V1.json').write_text(json.dumps(dict(rows=results,trades=details,notes='Same previously examined 15d evaluation, exploratory only, closed-minute next-open fills, 2000 synthetic equity, 2x. EXT uses close-time positive net proxy and directional flow/momentum; STALL uses nonpositive directional flow/momentum and peak below ARM. No live orders.'),indent=2))
