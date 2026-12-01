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
import joblib,hashlib,sklearn
M=Path("models/pilot_v1");manifest=[]
market=np.median(np.stack([p['r5']/np.maximum(p['r45'],1e-9) for p in parts if p['d']=='LONG']),axis=0)
for d in ('LONG','SHORT'):
 for reg in (-1,1):
  ps=[p for p in parts if p['d']==d]
  masks=[p['valid']&(p['reg']==reg)&(p['ix']>=135)&(p['ix']<135+10*1440-15) for p in ps]
  X=np.concatenate([p['X'][m] for p,m in zip(ps,masks)]);y=np.concatenate([p['net5'][m]>.86 for p,m in zip(ps,masks)])
  model=HistGradientBoostingClassifier(max_iter=45,max_leaf_nodes=15,min_samples_leaf=150,l2_regularization=3,early_stopping=False,random_state=1).fit(X,y)
  name=f"{d}_{reg}.joblib"
  tmp=M/(name+".tmp");joblib.dump(model,tmp);tmp.replace(M/name)
  manifest.append(dict(file=name,direction=d,regime=reg,sha256=hashlib.sha256((M/name).read_bytes()).hexdigest(),train_rows=int(len(X)),features=int(X.shape[1])))
  for p in ps:
   valid=p['valid']&(p['reg']==reg)
   ids=np.flatnonzero(valid);scores=np.full(len(valid),np.nan);scores[ids]=model.predict_proba(p['X'][ids])[:,1]
   # Independent calibration scores, no fitted training scores used for threshold.
   cal=valid&(p['ix']>=135+10*1440)&(p['ix']<135+15*1440-15)
   a=scores[cal]
   if len(a)<120:continue
   base={q:float(np.quantile(a,q)) for q in (.965,.98,.99,.992,.995)}
   calibration.append(dict(symbol=p['sym'],direction=d,regime=reg,n=len(a),base=base))

  print('SAVED',d,reg,flush=True)
(M/'manifest.json').write_text(json.dumps(dict(schema='pilot.model.v1',models=manifest,calibration=calibration,sklearn=sklearn.__version__,features=['ret1','ret3','ret5','ret15','ret30','ret45','flow1','flow3','flow5','flow15','flow30','flow45','prep_score','volume5','break_noise','prior5_noise','flow_delta','volume1','noise'],training='historical 10d fit, 5d calibration, not production validated',order_authorized=False),indent=2))
print('PACKAGE',len(manifest),len(calibration),flush=True)
