"""Exploratory chronological replay on cached public data. No live authority."""
import gzip,json,hashlib
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sklearn.metrics import roc_auc_score,average_precision_score,brier_score_loss
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.extreme_momentum_v1 import MS

def main():
 root=Path('research/results')
 source=json.loads((root/'BINANCE1_PRE_TRIGGER_24H_20261124.json').read_text())
 cache=json.load(gzip.open(root/'BINANCE1_PUBLIC_1M_24H_20261124.json.gz','rt'))
 assert cache['start']==source['start_ms'] and cache['end']==source['end_ms']
 u=source['universe']; syms=u+['BTCUSDT','ETHUSDT']
 rows=[]
 for s in syms:
  raw=cache['raw'][s]
  assert hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()==source['digests'][s],s
  rows.append(parse_closed_klines(raw,asof_ms=cache['end']))
 C,H,L,Q,B=[np.array([[b[k] for b in r] for r in rows],float) for k in ('c','h','l','quote_volume','taker_buy_quote_volume')]
 n=len(u); idx=np.arange(135,C.shape[1]-15)
 times=cache['start']-135*MS+(idx+1)*MS
 mid=(cache['start']+cache['end'])//2
 train=times<mid-15*MS; test=times>=mid
 # Features at t only. Each row is coin x minute x direction; train/test separated by clock.
 fs={}
 def ret(k,lag=0):return 100*(C[:,idx-lag]/C[:,idx-lag-k]-1)
 def fl(k,lag=0):
  q=sum(Q[:,idx-lag-j] for j in range(k)); b=sum(B[:,idx-lag-j] for j in range(k))
  return 2*b/np.maximum(q,1e-12)-1
 for k in (1,3,5,15,30,45,60):
  r=ret(k); market=np.median(r[:n],axis=0)
  fs['ret'+str(k)]=r[:n];fs['rel'+str(k)]=r[:n]-market
  if k in (15,30,60):
   fs['market'+str(k)]=np.broadcast_to(market,(n,len(idx)))
   fs['btc'+str(k)]=np.broadcast_to(r[n],(n,len(idx)))
   fs['eth'+str(k)]=np.broadcast_to(r[n+1],(n,len(idx)))
   fs['breadth'+str(k)]=np.broadcast_to((r[:n]>0).mean(axis=0)-.5,(n,len(idx)))
 for k in (1,3,5,15):fs['flow'+str(k)]=fl(k)[:n]
 fs['flowdelta5']= (fl(5)-fl(5,5))[:n]
 fs['reldelta15']=fs['rel15']-(ret(15,5)[:n]-np.median(ret(15,5)[:n],axis=0))
 fs['retdelta5']=fs['ret5']-ret(5,5)[:n]
 signed=set(fs)
 ranges=100*(H-L)/C
 for k in (5,15,30,60):
  fs['volatility'+str(k)]=np.sqrt(np.mean(np.stack([ret(1,j)[:n]**2 for j in range(k)]),axis=0))
  fs['range'+str(k)]=np.mean(np.stack([ranges[:n,idx-j] for j in range(k)]),axis=0)
 fs['volatility_ratio']=fs['volatility5']/np.maximum(fs['volatility30'],1e-6)
 fs['compression']=fs['range5']/np.maximum(fs['range30'],1e-6)
 median=np.median(np.stack([Q[:n,idx-j] for j in range(1,31)]),axis=0)
 fs['volume1']=np.log1p(Q[:n,idx]/np.maximum(median,1e-12))
 fs['volume5']=np.log1p(np.mean(np.stack([Q[:n,idx-j] for j in range(5)]),axis=0)/np.maximum(median,1e-12))
 names=list(fs); X=np.concatenate([np.stack([fs[k]*sign if k in signed else fs[k] for k in names],axis=-1).reshape(-1,len(names)) for sign in (1,-1)])
 f={h:100*(C[:n,idx+h]/C[:n,idx]-1) for h in (1,3,5,10,15)}
 returns={h:np.concatenate([f[h].ravel(),-f[h].ravel()]) for h in f}
 y=(returns[5]>=1).astype(int)
 tr=np.tile(train,n*2);te=np.tile(test,n*2)
 t=np.tile(times,n*2);coin=np.tile(np.repeat(np.arange(n),len(idx)),2);direction=np.repeat([1,-1],n*len(idx))
 clf=HistGradientBoostingClassifier(max_iter=80,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=3,random_state=1,early_stopping=False)
 reg=HistGradientBoostingRegressor(max_iter=80,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=3,random_state=1,early_stopping=False)
 clf.fit(X[tr],y[tr]);reg.fit(X[tr],returns[5][tr])
 p=clf.predict_proba(X)[:,1];edge=reg.predict(X)
 def metrics(a):
  return {'n':int(a.sum()),'base_rate':float(y[a].mean()),'auc':float(roc_auc_score(y[a],p[a])),'ap':float(average_precision_score(y[a],p[a])),'brier':float(brier_score_loss(y[a],p[a]))}
 def evaluate(mask,score):
  # Greedy causal selection, per coin 15m cooldown, one direction per timestamp, ties score first.
  ids=np.flatnonzero(mask);order=ids[np.lexsort((-score[ids],t[ids]))]; last={}; kept=[]
  for i in order:
   c=coin[i]
   if t[i]-last.get(c,0)<15*MS:continue
   last[c]=t[i];kept.append(i)
  a=np.array(kept,dtype=int)
  if not len(a):return {'n':0}
  return {'n':len(a),'strong_rate':float(y[a].mean()),'net':{str(h):float(np.mean(returns[h][a]-.14)) for h in returns},'win5':float(np.mean(returns[5][a]>.14)),'long':int((direction[a]==1).sum()),'short':int((direction[a]==-1).sum())}
 results={}
 for label,score in [('probability',p),('economic_edge',edge)]:
  results[label]={}
  for q in (.90,.95,.99):
   threshold=float(np.quantile(score[tr],q));results[label][str(q)]={'threshold_train':threshold,'train':evaluate(tr&(score>=threshold),score),'test':evaluate(te&(score>=threshold),score)}
 # Individual feature test AUC; direction oriented as learned solely on train.
 individual=[]
 for j,k in enumerate(names):
  a=roc_auc_score(y[tr],X[tr,j]);b=roc_auc_score(y[te],X[te,j]);individual.append({'feature':k,'train_auc':float(max(a,1-a)),'test_auc':float(b if a>=.5 else 1-b)})
 individual.sort(key=lambda x:x['train_auc'],reverse=True)
 result={'source':'cached 24h','api_calls':0,'train':metrics(tr),'test':metrics(te),'results':results,'individual':individual,'cost_pct':.14,'order_authorized':False,'notes':'Overlapping labels; exploratory same-day chronological split; training thresholds only; 15m coin cooldown; no actual fills.'}
 (root/'BINANCE1_MOVEMENT_PREDICTABILITY_20261124.json').write_text(json.dumps(result,indent=2))
 print('METRICS',result['train'],result['test'],flush=True)
 for k,v in results.items():
  for q,z in v.items():print(k,q,z,flush=True)
 print('TOP_FEATURES',individual[:10],flush=True)
if __name__=='__main__':main()
