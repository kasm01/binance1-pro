"""All-minute retrospective label study. No live, account, or order access."""
import json,gzip,hashlib,requests
from pathlib import Path
import numpy as np
from scanner.extreme_momentum_v1 import MS
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.market_breadth_shadow_v1 import snapshot

def main():
 src=json.load(open('research/results/BINANCE1_PRE_TRIGGER_24H_20261124.json'))
 start,end=src['start_ms'],src['end_ms']; u=src['universe']; syms=sorted(set(u)|{'BTCUSDT','ETHUSDT'})
 cache=Path('research/results/BINANCE1_PUBLIC_1M_24H_20261124.json.gz')
 rawmap={}; errors={}; calls=0; session=requests.Session()
 if cache.exists():
  saved=json.load(gzip.open(cache,'rt'))
  if saved['start']==start and saved['end']==end:rawmap=saved['raw']
 histories={}
 for sym in syms:
  try:
   raw=rawmap.get(sym)
   if raw is None:
    raw=[]
    for a,b in [(start-135*MS,start+650*MS),(start+650*MS,end)]:
     calls+=1;r=session.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','startTime':a,'endTime':b-1,'limit':1000},timeout=12);r.raise_for_status();raw.extend(r.json())
   if hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()!=src['digests'][sym]:raise ValueError('hash mismatch')
   rows=parse_closed_klines(raw,asof_ms=end)
   if len(rows)!=1575:raise ValueError('bad length')
   histories[sym]=rows;rawmap[sym]=raw
  except Exception as exc:errors[sym]=str(exc)
 print('DATA',len(histories),'CALLS',calls,'ERRORS',errors,flush=True)
 if errors:raise RuntimeError('incomplete synchronized dataset')
 with gzip.open(cache,'wt',compresslevel=5) as f:json.dump({'start':start,'end':end,'raw':rawmap},f,separators=(',',':'))
 C=np.array([[b['c'] for b in histories[s]] for s in u]); H=np.array([[b['h'] for b in histories[s]] for s in u]); L=np.array([[b['l'] for b in histories[s]] for s in u]); Q=np.array([[b['quote_volume'] for b in histories[s]] for s in u]); B=np.array([[b['taker_buy_quote_volume'] for b in histories[s]] for s in u])
 n=C.shape[1]; idx=np.arange(134,n-15); mid=(start+end)//2
 times=start-135*MS+(idx+1)*MS
 regimes=[]
 for i in idx:
  ctx=snapshot({s:histories[s][i-60:i+1] for s in syms},u,close_ms=int(start-135*MS+(i+1)*MS))
  regimes.append(ctx.get('direction','UNVERIFIED'))
 regimes=np.array(regimes)
 print('REGIMES',dict(zip(*np.unique(regimes,return_counts=True))),flush=True)
 # Fixed terminal returns, not selected peaks. Both sides scanned, all anchors with full horizon.
 counts={}
 for h in (1,3,5,10,15):
  f=100*(C[:,idx+h]/C[:,idx]-1)
  counts[str(h)]={str(k):{'LONG':int((f>=k).sum()),'SHORT':int((f<=-k).sum())} for k in (.5,1,1.5,2)}
 print('COUNTS',counts,flush=True)
 f=100*(C[:,idx+5]/C[:,idx]-1)
 # Primary event: >=1% terminal 5m move. Controls: absolute return <=0.15%, or >=1% opposite.
 # Overlapping anchors counted explicitly. No claim of independent observations or exact onset.
 feature_summary={}; splits={'all':np.ones(len(idx),bool),'first':times<mid-15*MS,'second':times>=mid}
 def feat(j,sign):
  r=lambda k:sign*100*(C[:,j]/C[:,j-k]-1)
  def flow(k,offset=0):
   a=j-offset; q=np.stack([Q[:,a-z] for z in range(k)]).sum(axis=0); b=np.stack([B[:,a-z] for z in range(k)]).sum(axis=0)
   return sign*(2*b/np.maximum(q,1e-12)-1)
  med=np.median(np.stack([Q[:,j-z] for z in range(1,31)]),axis=0)
  vol=Q[:,j]/np.maximum(med,1e-12)
  r15=r(15);market=sign*np.median(100*(C[:,j]/C[:,j-15]-1),axis=0)
  return {'ret1':r(1),'ret3':r(3),'ret5':r(5),'ret15':r15,'ret30':r(30),'relative15':r15-market,'flow1':flow(1),'flow5':flow(5),'flow15':flow(15),'flow_delta5':flow(5)-flow(5,5),'volume1':vol,'compression':(np.max(np.stack([H[:,j-z] for z in range(10)]),axis=0)-np.min(np.stack([L[:,j-z] for z in range(10)]),axis=0))/np.maximum(np.max(np.stack([H[:,j-z] for z in range(10,30)]),axis=0)-np.min(np.stack([L[:,j-z] for z in range(10,30)]),axis=0),1e-12)}
 def stats(a,m):
  z=a[m];return round(float(np.median(z)),5) if z.size else None
 for sign,d in [(1,'LONG'),(-1,'SHORT')]:
  y=sign*f; pos=y>=1; flat=np.abs(f)<=.15; opp=y<=-1
  feature_summary[d]={}
  for lead in (45,30,15,10,5,3,1,0):
   z=feat(idx-lead,sign); out={}
   for split,mask in splits.items():
    # Compare within same anchor regime, retaining separate counts.
    for regime in ('ALL','LONG','SHORT','NEUTRAL'):
     tm=mask if regime=='ALL' else mask&(regimes==regime)
     masks={'strong':pos&tm,'flat':flat&tm,'opposite':opp&tm}
     out[split+'_'+regime]={k:{'n':int(m.sum()),'median':{name:stats(v,m) for name,v in z.items()}} for k,m in masks.items()}
   feature_summary[d][str(lead)]=out
  print('DIRECTION',d,'positive',int(pos.sum()),'flat',int(flat.sum()),'opposite',int(opp.sum()),flush=True)
 # Four types: context is direction of prior 30m, measured at anchor only.
 prior=100*(C[:,idx]/C[:,idx-30]-1)
 types={}
 for sign,d in [(1,'LONG'),(-1,'SHORT')]:
  y=sign*f
  for mode,mask in [('CONTINUATION',sign*prior>=.35),('REVERSAL',sign*prior<=-.35),('UNRESOLVED',np.abs(prior)<.35)]:
   types[d+'_'+mode]={'anchors':int(mask.sum()),'strong':int((mask&(y>=1)).sum()),'opposite':int((mask&(y<=-1)).sum())}
 result={'source_window':{'start':start,'end':end},'symbols':u,'calls':calls,'errors':errors,'anchors_per_symbol':len(idx),'threshold_counts':counts,'primary_label':'5m terminal directional return >=1%; flat abs <=0.15%; opposite <=-1%; overlapping anchors, not unique moves','type_counts':types,'feature_summary':feature_summary,'orders':0,'ready':False}
 Path('research/results/BINANCE1_PRE_MOVE_BEHAVIOR_20261124.json').write_text(json.dumps(result,indent=2))
 print('TYPES',types,flush=True)
 for d in ('LONG','SHORT'):
  for lead in ('45','30','15','5','1','0'):
   v=feature_summary[d][lead]['all_ALL'];print(d,lead,{k:{n:v[k]['median'][n] for n in ('ret5','relative15','flow5','flow_delta5','volume1','compression')} for k in ('strong','flat','opposite')},flush=True)
if __name__=='__main__':main()
