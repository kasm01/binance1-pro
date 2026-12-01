"""Offline shadow comparison, fixed rules; public candles only."""
import json, hashlib, statistics, requests
from collections import defaultdict
from research.compare_early_revalidation_40_v1 import inspect_symbol
from scanner.scalp_preparation_shadow_v1 import inspect_preparation
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.extreme_momentum_v1 import MS
from pathlib import Path

def main():
 old=json.load(open('research/results/BINANCE1_EARLY_REVALIDATION_40COIN_COMPARISON_20261124.json'))
 symbols=json.load(open('run/signal_center/status.json'))['selected_symbols']
 at=old['exchange_asof_ms']; session=requests.Session(); events=[]; errors=[]; digests={}
 for sym in symbols:
  try:
   response=session.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','limit':750,'endTime':at-1},timeout=10)
   response.raise_for_status(); raw=response.json()
   digests[sym]=hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()
   rows=parse_closed_klines(raw,asof_ms=at)
   index={r['t']+MS:i for i,r in enumerate(rows)}
   for e in inspect_symbol(sym,rows):
    i=index[e['t']]; d=e['direction']; sign=1 if d=='LONG' else -1
    prior=[]
    for lead in range(5,46):
     j=i-lead
     p=inspect_preparation(sym,rows[max(0,j-89):j+1],observed_at_ms=rows[j]['t']+MS)
     if p['state']=='PREPARATION_SHADOW':prior.append((lead,p['direction'],p['mode']))
    # most recent directional preparation, including opposite direction
    latest=prior[0] if prior else None
    strict=next((p for p in prior if p[0]>=30),None)
    rec={'symbol':sym,'t':e['t'],'direction':d,'latest':latest,'strict30_45':strict,'checks':{k:v['state'] for k,v in e['checks'].items()},'entries':{}}
    for cp in (0,1,3,5):
     price=rows[i+cp]['c']; future=rows[i+cp+1:i+cp+16]
     if len(future)!=15 or any(b['t']!=rows[i+cp]['t']+(k+1)*MS for k,b in enumerate(future)):continue
     path=[{'o':sign*100*(b['o']/price-1),'c':sign*100*(b['c']/price-1),'hi':max(sign*100*(b['h']/price-1),sign*100*(b['l']/price-1)),'lo':min(sign*100*(b['h']/price-1),sign*100*(b['l']/price-1))} for b in future]
     rec['entries'][str(cp)]={'price':price,'path':path}
    events.append(rec)
  except Exception as exc:errors.append({'symbol':sym,'error':repr(exc)})
 def summarize(sample,cp,h,cost=.14):
  vals=[e['entries'][str(cp)]['path'][h-1]['c']-cost for e in sample if str(cp) in e['entries']]
  return {'n':len(vals),'mean':round(statistics.mean(vals),4) if vals else None,'wins':sum(v>0 for v in vals)}
 groups=defaultdict(list)
 for e in events:
  for label,key in [('5_45','latest'),('30_45','strict30_45')]:
   p=e[key]; mode='NONE' if p is None else p[2] if p[1]==e['direction'] else 'OPPOSITE'
   groups[label+'_'+mode].append(e)
 groups['ALL']=events
 result={g:{str(h):summarize(v,0,h) for h in (1,3,5,10,15)} for g,v in sorted(groups.items())}
 for cp in (1,3,5):
  result[str(cp)+'m_CONTINUE']={str(h):summarize([e for e in events if e['checks'][str(cp)]=='CONTINUE_OBSERVE'],cp,h) for h in (1,3,5,10,15)}
 output={'asof':at,'symbols':symbols,'digests':digests,'errors':errors,'events':events,'summary':result,'cost_pct':.14,'orders':0,'ready':False}
 path=Path('research/results/BINANCE1_PREPARED_ENTRY_COST_20261124.json');path.write_text(json.dumps(output,indent=2))
 print('EVENTS',len(events),'ERRORS',errors)
 for g,v in result.items():print(g, v)
if __name__=='__main__':main()
