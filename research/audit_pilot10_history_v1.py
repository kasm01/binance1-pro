"""Same historical window for pilot candidates; public read only."""
import gzip,json,time,requests,os
from pathlib import Path
import numpy as np
R=Path('research/results');D=R/'public_1m_7d_20261124';MS=60000
symbols=['PIEVERSEUSDT','ARIAUSDT','ELSAUSDT','PROMUSDT','VVVUSDT','INJUSDT','PHAROSUSDT','AKEUSDT','QNTUSDT','TRXUSDT']
base=json.load(gzip.open(D/'BTCUSDT.json.gz','rt'));start=base['start'];end=base['end'];calls=0;errors={};blocked=False
s=requests.Session()
for sym in symbols:
 p=D/(sym+'.json.gz')
 if p.exists():continue
 if blocked:errors[sym]='deferred due to request limit';continue
 try:
  raw=[]
  for a in range(start,end,1500*MS):
   b=min(a+1500*MS,end)
   calls+=1;r=s.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=a,endTime=b-1,limit=1500),timeout=15)
   if r.status_code in (418,429) or int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=1100:blocked=True
   r.raise_for_status();raw.extend(r.json());time.sleep(.35)
   if blocked:raise RuntimeError('request weight limit')
  assert len(raw)==len(base['raw']) and all(int(x[0])==int(y[0]) for x,y in zip(raw,base['raw']))
  tmp=p.with_suffix('.tmp')
  with gzip.open(tmp,'wt') as f:json.dump(dict(start=start,end=end,raw=raw),f)
  os.replace(tmp,p);print('FETCHED',sym,len(raw),flush=True)
 except Exception as e:errors[sym]=str(e);print('ERROR',sym,str(e),flush=True)
t=np.array([int(x[0])+MS for x in base['raw']]);idx=np.flatnonzero((t>=start+135*MS)&(t<=end)&(t%(5*MS)==0))
btc=np.array([float(x[4]) for x in base['raw']]);b=100*np.diff(np.log(btc[idx]));mid=(start+135*MS+end)//2
masks=[t[idx[1:]]<=mid,t[idx[:-1]]>=mid]
depth={e['symbol']:e for e in json.load(open(R/'BINANCE1_SHORTLIST_DEPTH_20261125.json'))['rows']}
out=[]
for sym in symbols:
 p=D/(sym+'.json.gz')
 if not p.exists():continue
 x=json.load(gzip.open(p,'rt'));assert x['start']==start and x['end']==end and all(int(a[0])==int(bb[0]) for a,bb in zip(x['raw'],base['raw'])) and len(x['raw'])==len(t)
 c=np.array([float(v[4]) for v in x['raw']]);y=100*np.diff(np.log(c[idx]));periods=[]
 for m in masks:
  a=b[m];v=y[m];flat=np.abs(a)<=.1
  periods.append(dict(corr=float(np.corrcoef(a,v)[0,1]),flat_move=float(100*np.mean(abs(v[flat])>=.5)),long=int(sum(v[flat]>=.5)),short=int(sum(v[flat]<=-.5)),flat_n=int(flat.sum()),strong=float(100*np.mean(abs(v)>=1))))
 d=depth.get(sym,{})
 row=dict(symbol=sym,train=periods[0],test=periods[1],spread=d.get('spread_bps'),depth10=d.get('depth10'))
 out.append(row);print(sym,periods[0],periods[1],row['spread'],row['depth10'],flush=True)
(R/'BINANCE1_PILOT10_HISTORY_20261125.json').write_text(json.dumps(dict(symbols=symbols,rows=out,errors=errors,calls=calls,start=start+135*MS,end=end,order_authorized=False),indent=2))
print('DONE',len(out),calls,errors,flush=True)
