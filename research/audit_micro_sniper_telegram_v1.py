"""Bounded public aggTrade replay around five confirmed Telegram sends.
No trading, no live routing. Full pagination and ID continuity required."""
import json,time,requests,bisect,gzip,statistics
from pathlib import Path
from scanner.micro_sniper_signal_shadow_v1 import inspect
ROOT=Path('research/results');MS=60000
events=json.load(open(ROOT/'BINANCE1_LATEST_TELEGRAM_20261125.json'))['events']
s=requests.Session();calls=0;blocked=False
def get(params):
 global calls,blocked
 if blocked or calls>=90:raise RuntimeError('request budget exhausted')
 calls+=1
 r=s.get('https://fapi.binance.com/fapi/v1/aggTrades',params=params,timeout=12)
 if r.status_code in (418,429) or int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=1100:blocked=True
 r.raise_for_status();time.sleep(.35);return r.json()
def fetch(sym,start,end):
 # bounded time window, paginate by ID until first print after end or short page
 page=get(dict(symbol=sym,startTime=start,endTime=end-1,limit=1000))
 rows=[];prev=None
 while page:
  for x in page:
   a=int(x['a']);t=int(x['T'])
   if prev is not None and a!=prev+1:raise ValueError('aggTrade id gap')
   prev=a
   if t>=end:return rows
   if t<start:raise ValueError('trade before window')
   if rows and t<rows[-1][0]:raise ValueError('time reversal')
   if type(x['m']) is not bool:raise ValueError('maker missing')
   rows.append((t,float(x['p']),float(x['q']),x['m']))
  if len(page)<1000:return rows
  page=get(dict(symbol=sym,fromId=prev+1,limit=1000))
 return rows
out=[]
for e in events:
 t=e['t']//MS*MS; sym=e['symbol'];d=e['direction'];sg=1 if d=='LONG' else -1
 try:
  rows=fetch(sym,t-5*MS,t+7*MS)
  if not rows:raise ValueError('no prints')
  times=[r[0] for r in rows];candidates=[];all_candidates=[]
  for minute in range(t-5*MS,t+MS,MS):
   chunk=rows[bisect.bisect_left(times,minute):bisect.bisect_left(times,minute+MS)]
   for direction in ('LONG','SHORT'):
    for sec in (5,10,15,20,30,36):
     a=inspect(chunk,minute,sec,direction,coverage_verified=True)
     if a['state']!='MICRO_CANDIDATE':continue
     a['lead_s']=(e['t']-a['close_ms'])/1000
     # earliest per minute and direction, fixed horizons from detection
     for h in (1,3,5):
      k=bisect.bisect_left(times,a['close_ms']+h*MS)
      if k<len(rows) and times[k]-a['close_ms']-h*MS<=10000:
       a[f'gross{h}']= (1 if direction=='LONG' else -1)*100*(rows[k][1]/a['price']-1)
     # first print following 30s manual reaction; 5m from target
     j=bisect.bisect_left(times,a['close_ms']+30000);k=bisect.bisect_left(times,a['close_ms']+330000)
     if j<len(rows) and k<len(rows) and times[j]-a['close_ms']-30000<=10000 and times[k]-a['close_ms']-330000<=10000:
      a['net5_delay30']=(1 if direction=='LONG' else -1)*100*(rows[k][1]/rows[j][1]-1)-.14
     all_candidates.append(a)
     if direction==d and a['lead_s']>0:candidates.append(a)
     break
  record=dict(symbol=sym,direction=d,t=e['t'],prints=len(rows),candidates=candidates,all_candidates=all_candidates)
  out.append(record);print(sym,d,'prints',len(rows),'same',[(round(a['lead_s'],1),round(a['ret_pct'],3),round(a['flow'],3),round(a.get('net5_delay30',999),3)) for a in candidates],'opposite',sum(a['direction']!=d for a in all_candidates),flush=True)
  with gzip.open(ROOT/f'MICRO_RAW_{sym}_{t}.json.gz','wt') as f:json.dump(rows,f)
 except Exception as ex:
  out.append(dict(symbol=sym,direction=d,t=e['t'],error=str(ex)));print('ERROR',sym,str(ex),flush=True)
  if blocked or calls>=90:break
 finally:
  (ROOT/'BINANCE1_MICRO_SNIPER_TELEGRAM_20261125.json').write_text(json.dumps(dict(events=out,calls=calls,order_authorized=False,telegram_ready=False,notes='Selected around known messages, not an unbiased signal backtest. Trade prints not executable quotes.'),indent=2))
print('DONE',calls,flush=True)
