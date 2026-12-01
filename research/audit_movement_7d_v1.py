"""Frozen one-day trained candidate, retrospective disjoint 7d historical check.
No live trading, no account calls. Per-day bounded memory; cache raw public bars.
"""
import gzip,json,hashlib,requests,time,concurrent.futures,os
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score,average_precision_score,brier_score_loss
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.extreme_momentum_v1 import MS
from datetime import datetime,timezone,timedelta
ROOT=Path('research/results')
DAY=1440*MS
TZ=timezone(timedelta(hours=3))

def features(rows,n,idx):
 C,H,L,Q,B=[np.array([[b[k] for b in r] for r in rows],float) for k in ('c','h','l','quote_volume','taker_buy_quote_volume')]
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
 fs['flowdelta5']=(fl(5)-fl(5,5))[:n]
 fs['reldelta15']=fs['rel15']-(ret(15,5)[:n]-np.median(ret(15,5)[:n],axis=0))
 fs['retdelta5']=fs['ret5']-ret(5,5)[:n]
 signed=set(fs)
 ranges=100*(H-L)/C
 for k in (5,15,30,60):
  fs['volatility'+str(k)]=np.sqrt(np.mean(np.stack([ret(1,j)[:n]**2 for j in range(k)]),axis=0))
  fs['range'+str(k)]=np.mean(np.stack([ranges[:n,idx-j] for j in range(k)]),axis=0)
 fs['volatility_ratio']=fs['volatility5']/np.maximum(fs['volatility30'],1e-6)
 fs['compression']=fs['range5']/np.maximum(fs['range30'],1e-6)
 med=np.median(np.stack([Q[:n,idx-j] for j in range(1,31)]),axis=0)
 fs['volume1']=np.log1p(Q[:n,idx]/np.maximum(med,1e-12))
 fs['volume5']=np.log1p(np.mean(np.stack([Q[:n,idx-j] for j in range(5)]),axis=0)/np.maximum(med,1e-12))
 names=list(fs)
 X=np.concatenate([np.stack([fs[k]*sign if k in signed else fs[k] for k in names],axis=-1).reshape(-1,len(names)) for sign in (1,-1)])
 f={h:100*(C[:n,idx+h]/C[:n,idx]-1) for h in (1,3,5,10,15)}
 returns={h:np.concatenate([f[h].ravel(),-f[h].ravel()]) for h in f}
 r15=ret(15);r30=ret(30);m15=np.median(r15[:n],axis=0);m30=np.median(r30[:n],axis=0)
 reg=np.full(len(idx),'NEUTRAL',dtype='<U7')
 for sign,name in [(1,'LONG'),(-1,'SHORT')]:
  ok=(sign*m15>0)&(sign*m30>0)&((sign*r15[:n]>0).mean(axis=0)>=.6)&(sign*r30[n]>0)&(sign*r30[n+1]>0)
  reg[ok]=name
 return X,returns,reg

def main():
 source=json.loads((ROOT/'BINANCE1_PRE_TRIGGER_24H_20261124.json').read_text())
 original=json.loads((ROOT/'BINANCE1_MOVEMENT_PREDICTABILITY_20261124.json').read_text())
 cache=json.load(gzip.open(ROOT/'BINANCE1_PUBLIC_1M_24H_20261124.json.gz','rt'))
 u=source['universe']; syms=u+['BTCUSDT','ETHUSDT']; n=len(u)
 trainrows=[]
 for s in syms:
  raw=cache['raw'][s]
  assert hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()==source['digests'][s]
  trainrows.append(parse_closed_klines(raw,asof_ms=cache['end']))
 idx=np.arange(135,len(trainrows[0])-15)
 X,r,_=features(trainrows,n,idx);t=cache['start']-135*MS+(idx+1)*MS
 tr=np.tile(t<(cache['start']+cache['end'])//2-15*MS,n*2)
 clf=HistGradientBoostingClassifier(max_iter=80,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=3,random_state=1,early_stopping=False)
 clf.fit(X[tr],(r[5][tr]>=1).astype(int))
 threshold=float(np.quantile(clf.predict_proba(X[tr])[:,1],.99))
 assert abs(threshold-original['results']['probability']['0.99']['threshold_train'])<1e-9,(threshold,original['results']['probability']['0.99']['threshold_train'])
 print('FROZEN_THRESHOLD',threshold,flush=True)
 del X,r,trainrows,cache
 # Historical period predates training. Exclude 15 minutes before original window.
 end=source['start_ms']-15*MS; start=end-7*DAY
 raw_start=start-135*MS
 folder=ROOT/'public_1m_7d_20261124';folder.mkdir(exist_ok=True)
 errors={};calls=0;hist={};blocked=False
 def fetch(sym):
  nonlocal blocked
  path=folder/(sym+'.json.gz'); count=0
  try:
   if path.exists():
    saved=json.load(gzip.open(path,'rt'));assert saved['start']==raw_start and saved['end']==end
    raw=saved['raw']
   else:
    if blocked:return sym,None,count,'rate limit: fetch deferred'
    raw=[]
    with requests.Session() as sess:
     for a in range(raw_start,end,499*MS):
      b=min(a+499*MS,end);count+=1
      rr=sess.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','startTime':a,'endTime':b-1,'limit':499},timeout=20)
      if rr.status_code in (418,429):
       blocked=True
       raise RuntimeError('rate limit '+str(rr.status_code)+' retry-after='+str(rr.headers.get('Retry-After')))
      rr.raise_for_status();raw.extend(rr.json())
      time.sleep(.30)
   rows=parse_closed_klines(raw,asof_ms=end)
   assert len(rows)==(end-raw_start)//MS and rows[0]['t']==raw_start and rows[-1]['t']+MS==end,('incomplete',len(rows))
   if not path.exists():
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt',compresslevel=4) as f:json.dump({'start':raw_start,'end':end,'raw':raw},f,separators=(',',':'))
    os.replace(tmp,path)
   return sym,rows,count,None
  except Exception as exc:return sym,None,count,str(exc)
 with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
  for sym,rows,count,error in pool.map(fetch,syms):
   calls+=count
   if error:errors[sym]=error
   else:hist[sym]=rows
   if (len(hist)+len(errors))%7==0:print('FETCH',len(hist),len(errors),'CALLS',calls,flush=True)
 print('DATA',len(hist),'ERRORS',errors,'CALLS',calls,flush=True)
 if errors:
  (ROOT/'BINANCE1_MOVEMENT_7D_DATA_GAPS_20261124.json').write_text(json.dumps({'errors':errors,'calls':calls},indent=2))
  return
 events=[];last={};ys=[];ps=[];daily=[]
 for d in range(7):
  lo=d*1440;hi=min((d+1)*1440+135+15,len(hist[syms[0]]))
  rows=[hist[s][lo:hi] for s in syms]
  idx=np.arange(135,min(1575,len(rows[0])-15))
  X,r,reg=features(rows,n,idx);p=clf.predict_proba(X)[:,1];y=(r[5]>=1).astype(int)
  ys.append(y);ps.append(p)
  t=raw_start+(lo+idx+1)*MS; tt=np.tile(t,n*2);cc=np.tile(np.repeat(np.arange(n),len(idx)),2);dd=np.repeat([1,-1],n*len(idx))
  rr=np.tile(reg,n*2); ids=np.flatnonzero(p>=threshold);order=ids[np.lexsort((-p[ids],tt[ids]))]
  for i in order:
   c=int(cc[i]);ts=int(tt[i])
   if ts-last.get(c,0)<15*MS:continue
   last[c]=ts; j=int(i%len(idx));ix=lo+int(idx[j]);sg=int(dd[i]);bars=hist[u[c]];price=bars[ix]['c'];fut=bars[ix+1:ix+16]
   path=[{'o':sg*100*(b['o']/price-1),'h':max(sg*100*(b[k]/price-1) for k in ('h','l')),'l':min(sg*100*(b[k]/price-1) for k in ('h','l')),'c':sg*100*(b['c']/price-1)} for b in fut]
   events.append({'symbol':u[c],'t':ts,'direction':'LONG' if sg==1 else 'SHORT','regime':str(rr[i]),'score':float(p[i]),'returns':{str(h):float(r[h][i]) for h in r},'path':path})
  daily.append({'day':d+1,'n':len(y),'auc':float(roc_auc_score(y,p)),'ap':float(average_precision_score(y,p)),'base_rate':float(y.mean())})
  print('DAY',d+1,'CUM_SIGNALS',len(events),'AUC',daily[-1]['auc'],flush=True)
 def stats(g):
  if not g:return {'n':0}
  a=np.array([[e['returns'][str(h)] for h in (1,3,5,10,15)] for e in g]);g3=a[:,1]-.14
  return {'n':len(g),'strong_rate':float((a[:,2]>=1).mean()),'gross':{str(h):float(a[:,j].mean()) for j,h in enumerate((1,3,5,10,15))},'net':{str(cost):{str(h):float(a[:,j].mean()-cost) for j,h in enumerate((1,3,5,10,15))} for cost in (.10,.14,.22)},'win3':float((g3>0).mean()),'pf3':float(g3[g3>0].sum()/(-g3[g3<0].sum())) if (g3<0).any() else None,'mfe3':float(np.mean([max(b['h'] for b in e['path'][:3]) for e in g])),'mae3':float(np.mean([min(b['l'] for b in e['path'][:3]) for e in g]))}
 groups={'ALL':events}
 for d in ('LONG','SHORT'):groups[d]=[e for e in events if e['direction']==d]
 for r in ('LONG','SHORT','NEUTRAL'):
  groups['MARKET_'+r]=[e for e in events if e['regime']==r]
  for d in ('LONG','SHORT'):groups['MARKET_'+r+'_'+d]=[e for e in events if e['regime']==r and e['direction']==d]
 for d in range(7):groups['DAY_'+str(d+1)]=[e for e in events if start+d*DAY<e['t']<=start+(d+1)*DAY]
 summary={k:stats(v) for k,v in groups.items()}
 per_symbol={s:stats([e for e in events if e['symbol']==s]) for s in u}
 y=np.concatenate(ys);p=np.concatenate(ps)
 result={'start':start,'end':end,'threshold':threshold,'calls':calls,'historical_not_prospective':True,'symbols':u,'daily':daily,'metrics':{'n':len(y),'auc':float(roc_auc_score(y,p)),'ap':float(average_precision_score(y,p)),'base_rate':float(y.mean()),'brier':float(brier_score_loss(y,p))},'summary':summary,'per_symbol':per_symbol,'events':events,'order_authorized':False}
 (ROOT/'BINANCE1_MOVEMENT_7D_20261124.json').write_text(json.dumps(result,indent=2))
 print('METRICS',result['metrics'],flush=True)
 for k,v in summary.items():print(k,v.get('n'),v.get('net',{}).get('0.14'),v.get('pf3'),flush=True)
 print('COINS',[(s,v['n'],round(v.get('net',{}).get('0.14',{}).get('3',0),4)) for s,v in sorted(per_symbol.items(),key=lambda z:z[1].get('net',{}).get('0.14',{}).get('3',-99))],flush=True)
if __name__=='__main__':main()
