import requests,json,time
from pathlib import Path
R=Path('research/results')
x=json.load(open(R/'BINANCE1_UNIVERSE_SHORTLIST_V2_20261125.json'))
syms=[e['symbol'] for e in x['rows'] if e['status'] in ('HISTORICAL_CANDIDATE','NEEDS_HISTORY')]
syms+=['BULLAUSDT','ELSAUSDT','AKEUSDT','PIEVERSEUSDT','ARIAUSDT','DOSUSDT','PHAROSUSDT']
out=[];s=requests.Session()
for sym in dict.fromkeys(syms):
 try:
  r=s.get('https://fapi.binance.com/fapi/v1/depth',params={'symbol':sym,'limit':20},timeout=8)
  r.raise_for_status();b=r.json();bid,ask=float(b['bids'][0][0]),float(b['asks'][0][0]);mid=(bid+ask)/2
  row={'symbol':sym,'spread_bps':10000*(ask-bid)/mid}
  for bp in (5,10,20):
   row['depth'+str(bp)]=min(sum(float(p)*float(q) for p,q in b['bids'] if float(p)>=mid*(1-bp/10000)),sum(float(p)*float(q) for p,q in b['asks'] if float(p)<=mid*(1+bp/10000)))
  out.append(row);print(sym,round(row['spread_bps'],2),*[round(row['depth'+str(i)]) for i in (5,10,20)],flush=True)
  time.sleep(.25)
 except Exception as e:
  print('ERROR',sym,str(e),flush=True)
  if isinstance(e,requests.HTTPError) and e.response.status_code in (418,429):break
(R/'BINANCE1_SHORTLIST_DEPTH_20261125.json').write_text(json.dumps({'rows':out,'asof':int(time.time()*1000),'order_authorized':False},indent=2))
