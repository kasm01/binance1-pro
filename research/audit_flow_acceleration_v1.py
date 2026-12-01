"""Same-cohort exploratory audit with chronological holdout; no trading."""
import json,statistics,requests,collections
from pathlib import Path
from scanner.extreme_momentum_v1 import MS
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.flow_acceleration_shadow_v1 import inspect_acceleration
def main():
 x=json.load(open('research/results/BINANCE1_PRE_TRIGGER_24H_20261124.json'))
 events=[e for e in x['events'] if e['type']=='PRE' and e['accepted'] and '15' in e['outcomes']]
 s=requests.Session(); errors={}; matched=[]; calls=0
 for sym in x['universe']:
  try:
   raw=[]
   for a,b in [(x['start_ms']-135*MS,x['start_ms']+650*MS),(x['start_ms']+650*MS,x['end_ms'])]:
    calls+=1;r=s.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','startTime':a,'endTime':b-1,'limit':1000},timeout=12);r.raise_for_status();raw.extend(r.json())
   import hashlib
   if hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()!=x['digests'][sym]:raise ValueError('source hash mismatch')
   rows=parse_closed_klines(raw,asof_ms=x['end_ms']); ix={b['t']+MS:i for i,b in enumerate(rows)}
   for e in events:
    if e['symbol']!=sym:continue
    i=ix[e['t']]
    if rows[i]['c']!=e['price']:raise ValueError('reference mismatch')
    f=inspect_acceleration(rows[max(0,i-60):i+1],e['direction'],close_ms=e['t'])
    if f['state']=='VERIFIED':matched.append(dict(e,features=f))
  except Exception as exc:errors[sym]=str(exc)
 print('MATCHED',len(matched),'EXPECTED',len(events),'CALLS',calls,'ERRORS',errors,flush=True)
 # Fixed illustrative gates; no thresholds selected by test results.
 gates={
 'BASE':lambda f:True,
 'FLOW_ACCEL':lambda f:f['flow3']>=.12 and f['flow_delta']>=.10,
 'PERSIST':lambda f:f['flow3']>=.12 and f['persistence']>=2 and f['flow5']>=.08,
 'PRICE_FLOW':lambda f:f['flow_delta']>=.10 and f['price_accel']>0 and f['progress']>=.65,
 'NOTIONAL':lambda f:f['impulse_notional_ratio']>=.60 and f['flow3']>=.12,
 'COMBINED':lambda f:f['flow3']>=.12 and f['flow_delta']>=.10 and f['persistence']>=2 and f['progress']>=.65 and f['ret15']<=1.5}
 mid=(x['start_ms']+x['end_ms'])//2
 def stats(g):
  return {'n':len(g),'early_match':sum(e['next_early_min'] is not None for e in g),'strict_early':sum(e['next_early_min'] is not None and e['next_early_min']>0 for e in g),'net':{str(h):round(statistics.mean(e['outcomes'][str(h)]['gross']-.14 for e in g),4) if g else None for h in (1,3,5,10,15)}}
 report={}
 for k,fn in gates.items():
  g=[e for e in matched if fn(e['features'])]
  report[k]={label:stats(v) for label,v in [('all',g),('first',[e for e in g if e['t']<mid-15*MS]),('second',[e for e in g if e['t']>=mid]),('long',[e for e in g if e['direction']=='LONG']),('short',[e for e in g if e['direction']=='SHORT'])]}
  print(k,report[k],flush=True)
 Path('research/results/BINANCE1_FLOW_ACCELERATION_20261124.json').write_text(json.dumps({'source':'BINANCE1_PRE_TRIGGER_24H_20261124.json','calls':calls,'errors':errors,'matched':len(matched),'summary':report,'events':matched,'orders':0,'ready':False},indent=2))
if __name__=='__main__':main()
