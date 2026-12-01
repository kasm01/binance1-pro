import json,time,requests
from pathlib import Path
from scanner.movement_lookback_v1 import inspect_lookback
R=Path('research/results')
events=[x['payload'] for x in map(json.loads,open(R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl')) if x['event']=='CANDIDATE']
rows=[];errors=[]
for sym in sorted({e['symbol'] for e in events}):
 a=[e for e in events if e['symbol']==sym];lo=min(e['t']//60000*60000 for e in a)-45*60000;hi=max(e['t']//60000*60000 for e in a)
 try:
  r=requests.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=lo,endTime=hi-1,limit=100),timeout=15);r.raise_for_status()
  if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=900:raise RuntimeError('API_WEIGHT_STOP')
  raw=r.json();assert len(raw)==(hi-lo)//60000
  bars=[dict(t=int(v[0]),o=float(v[1]),h=float(v[2]),l=float(v[3]),c=float(v[4]),quote_volume=float(v[7]),taker_buy_quote_volume=float(v[10])) for v in raw]
  assert all(b['t']==lo+i*60000 for i,b in enumerate(bars))
  for e in a:
   cut=e['t']//60000*60000;past=[b for b in bars if b['t']<cut]
   look=inspect_lookback(past,cut,e['direction'])
   rows.append(dict(symbol=sym,direction=e['direction'],observed_ms=e['observed_ms'],lookback=look))
  print(sym,len(raw),len(a),flush=True);time.sleep(.3)
 except Exception as ex:
  errors.append([sym,str(ex)])
  if 'API_WEIGHT_STOP' in str(ex) or isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429):break
(R/'BINANCE1_PILOT_V3_PREP_20261125.json').write_text(json.dumps(dict(rows=rows,errors=errors,notes='Historical closed 1m REST reconstruction strictly before candidate minute; not original live feed; no orders.'),indent=2))
print('DONE',len(rows),sum(e['lookback']['state']=='LOOKBACK_EVIDENCE' for e in rows),errors)
