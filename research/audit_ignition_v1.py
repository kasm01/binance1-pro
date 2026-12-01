"""Same historical cohort; exploratory gates, no order/notification calls."""
import json,statistics,requests,hashlib
from pathlib import Path
from scanner.extreme_momentum_v1 import MS
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.ignition_shadow_v1 import inspect_ignition

def main():
 x=json.load(open('research/results/BINANCE1_PRE_TRIGGER_24H_20261124.json'))
 a=json.load(open('research/results/BINANCE1_FLOW_ACCELERATION_20261124.json'))
 events=a['events']; session=requests.Session(); matched=[]; errors={}; calls=0
 for sym in x['universe']:
  try:
   raw=[]
   for begin,end in [(x['start_ms']-135*MS,x['start_ms']+650*MS),(x['start_ms']+650*MS,x['end_ms'])]:
    calls+=1;r=session.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','startTime':begin,'endTime':end-1,'limit':1000},timeout=12);r.raise_for_status();raw.extend(r.json())
   if hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()!=x['digests'][sym]:raise ValueError('hash mismatch')
   rows=parse_closed_klines(raw,asof_ms=x['end_ms']); ix={b['t']+MS:i for i,b in enumerate(rows)}
   for e in events:
    if e['symbol']!=sym:continue
    i=ix[e['t']]
    if rows[i]['c']!=e['price']:raise ValueError('reference mismatch')
    f=inspect_ignition(rows[i-60:i+1],e['direction'],close_ms=e['t'])
    if f['state']=='VERIFIED':matched.append(dict(e,ignition=f))
  except Exception as ex:errors[sym]=str(ex)
 print('MATCHED',len(matched),'EXPECTED',len(events),'CALLS',calls,'ERRORS',errors,flush=True)
 gates={
 'BASE':lambda f:True,
 'FIRST_BREAK':lambda f:f['first_break'],
 'COMPRESSION_BREAK':lambda f:f['first_break'] and f['compression']<=.65,
 'LOW_EXTENSION_BREAK':lambda f:f['first_break'] and f['prior5_noise']<=2 and f['prior15_noise']<=4 and f['break_noise']<=2,
 'PRE_FLOW_BREAK':lambda f:f['first_break'] and f['preflow']>=.05 and f['preflow_delta']>=.05,
 'IGNITION_COMBINED':lambda f:f['first_break'] and f['compression']<=.65 and f['prior5_noise']<=2 and f['prior15_noise']<=4 and f['break_noise']<=2 and f['preflow']>=.05,
 'NO_BREAK':lambda f:not f['first_break']}
 mid=(x['start_ms']+x['end_ms'])//2
 def stats(g):
  return {'n':len(g),'early_match':sum(e['next_early_min'] is not None for e in g),'strict_early':sum(e['next_early_min'] is not None and e['next_early_min']>0 for e in g),
          'net':{str(h):round(statistics.mean(e['outcomes'][str(h)]['gross']-.14 for e in g),4) if g else None for h in (1,3,5,10,15)}}
 report={}
 for k,fn in gates.items():
  g=[e for e in matched if fn(e['ignition'])]
  report[k]={label:stats(v) for label,v in [('all',g),('first',[e for e in g if e['t']<mid-15*MS]),('second',[e for e in g if e['t']>=mid]),('long',[e for e in g if e['direction']=='LONG']),('short',[e for e in g if e['direction']=='SHORT'])]}
  print(k,report[k],flush=True)
 Path('research/results/BINANCE1_IGNITION_20261124.json').write_text(json.dumps({'source':'BINANCE1_FLOW_ACCELERATION_20261124.json','calls':calls,'errors':errors,'matched':len(matched),'summary':report,'events':matched,'orders':0,'ready':False},indent=2))
if __name__=='__main__':main()
