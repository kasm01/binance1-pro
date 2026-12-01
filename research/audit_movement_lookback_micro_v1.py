import json,requests,time,statistics
from pathlib import Path
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.movement_lookback_v1 import inspect_lookback
R=Path('research/results');MS=60000
events=json.load(open(R/'BINANCE1_FIRST_IGNITION_20261125.json'))['results']
out=[]
for sym in sorted({e['symbol'] for e in events}):
 es=[e for e in events if e['symbol']==sym];start=min(e['t']//MS*MS for e in es)-45*MS;end=max(e['t']//MS*MS for e in es)
 r=requests.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=start,endTime=end-1,limit=100),timeout=10);r.raise_for_status()
 b=parse_closed_klines(r.json(),asof_ms=end)
 for e in es:
  t=e['t']//MS*MS;z=inspect_lookback([x for x in b if x['t']+MS<=t],t,e['direction']);assert z['state']=='LOOKBACK_EVIDENCE'
  out.append(dict(e,lookback=z))
 time.sleep(.4)
def summary(p):
 a=[e['net'] for e in out if p(e['lookback'])];return dict(n=len(a),mean=statistics.mean(a) if a else None,wins=sum(x>0 for x in a))
s={k:summary(p) for k,p in [('all',lambda z:True),('flow_improving',lambda z:z['flow_delta5']>0),('flow_fading',lambda z:z['flow_delta5']<=0),('extension_gt3',lambda z:z['extension5_noise']>3),('extension_le3',lambda z:z['extension5_noise']<=3),('volume_expanding',lambda z:z['volume_ratio5']>=1.5),('recent_against_prior',lambda z:z['recent3']['ret']*z['phases'][1]['ret']<0)]}
print(s)
for e in out:
 z=e['lookback'];print(e['symbol'],e['direction'],e['state'],[round(p['ret'],3) for p in z['phases']],round(z['flow_delta5'],3),round(z['extension5_noise'],2),round(e['net'],3))
(R/'BINANCE1_MOVEMENT_LOOKBACK_MICRO_20261125.json').write_text(json.dumps(dict(events=out,summary=s,order_authorized=False,notes='descriptive selected sample; no validated thresholds'),indent=2))
