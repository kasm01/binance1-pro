import json,time,requests,collections,statistics
from pathlib import Path
from scanner.movement_lookback_v1 import inspect_lookback
from scanner.pilot_prearm_shadow_v1 import PreArm
R=Path('research/results');p=R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl'
j=list(map(json.loads,p.open()));obs=[r['payload'] for r in j if r['event']=='OBSERVATION'];cand=[r['payload'] for r in j if r['event']=='CANDIDATE']
lo=min(e['t']//60000*60000 for e in obs);hi=max(e['t']//60000*60000 for e in obs)
syms=sorted({e['symbol'] for e in obs});cache={}
for sym in syms:
 start=lo-90*60000
 r=requests.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=start,endTime=hi-1,limit=150),timeout=15);r.raise_for_status()
 if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=900:raise RuntimeError('API_WEIGHT_STOP')
 raw=r.json();assert len(raw)==(hi-start)//60000
 bars=[dict(t=int(v[0]),o=float(v[1]),h=float(v[2]),l=float(v[3]),c=float(v[4]),quote_volume=float(v[7]),taker_buy_quote_volume=float(v[10])) for v in raw]
 assert all(b['t']==start+i*60000 for i,b in enumerate(bars))
 for t in range(lo-45*60000,hi+1,60000):
  i=(t-start)//60000
  for d in ('LONG','SHORT'):cache[sym,d,t]=inspect_lookback(bars[i-45:i],t,d)
 time.sleep(.3)
print('COVERAGE',len(obs),len(cand),len(cache),flush=True)
key=lambda e:(e['symbol'],e['direction'],e['observed_ms'])
diag={key(e):e for e in json.load(open(R/'BINANCE1_PILOT_V3_LOCK_DIAGNOSTICS_20261125.json'))['rows']}
results=[]
for th in (40,50,55,60):
 machine=PreArm(th);states={}
 for t in range(lo-45*60000,hi+1,60000):
  for sym in syms:
   for d in ('LONG','SHORT'):states[sym,d,t]=machine.update(sym,d,t,cache[sym,d,t])
 def state(e,d):return states[e['symbol'],d,e['t']//60000*60000]
 for lead in (0,5,15,30):
  def ok(e,d):
   a=state(e,d);return a is not None and a['lead_minutes']>=lead
  covered=[e for e in cand if ok(e,e['direction'])]
  sideobs=sum(ok(e,d) for e in obs for d in ('LONG','SHORT'))
  # Non-candidate ignition proxy, not the complete micro/entry gate.
  ignition=[(e,d) for e in obs for d in ('LONG','SHORT') if ok(e,d) and e['evidence'][d]['phase']['state'] in ('EARLY_IMPULSE','REVERSAL_ATTEMPT','CONTINUATION_IMPULSE')]
  matched=[diag[key(e)] for e in covered if key(e) in diag]
  z=dict(threshold=th,min_lead=lead,armed_side_observations=sideobs,ignition_observations=len(ignition),unique_ignition_minutes=len({(e['symbol'],d,e['t']//60000) for e,d in ignition}),candidates=len(covered),measured=len(matched),wins=sum(e['net']>0 for e in matched),mean=statistics.mean(e['net'] for e in matched) if matched else None)
  results.append(z);print(z,flush=True)
(R/'BINANCE1_PILOT_V3_PREARM_20261125.json').write_text(json.dumps(dict(rows=results,observations=len(obs),candidates=len(cand),notes='Historical closed bars reconstructed, continuous same-regime qualifying state capped at 45min; lead since qualifying run, not predicted movement time; repeated side observations not independent; diagnostic ROI 3x hybrid existing candidate subset only; no live authority.',order_authorized=False),indent=2))
