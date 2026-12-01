"""Read-only research reconstruction. No trading/account/state writes."""
from __future__ import annotations
import json, requests, statistics, collections, time
from research.compare_early_revalidation_40_v1 import inspect_symbol
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.extreme_momentum_v1 import MS

PATH='research/results/BINANCE1_EARLY_REVALIDATION_40COIN_COMPARISON_20261124.json'
old=json.load(open(PATH)); at=old['exchange_asof_ms']
symbols=json.load(open('run/signal_center/status.json'))['selected_symbols']
S=requests.Session(); gathered=[]; errors=[]
for sym in symbols:
 try:
  response=S.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','limit':750,'endTime':at-1},timeout=15)
  response.raise_for_status()
  rows=parse_closed_klines(response.json(),asof_ms=at)
  indexed={r['t']+MS:i for i,r in enumerate(rows)}
  for evt in inspect_symbol(sym,rows):
   i=indexed.get(evt['t'])
   if i is not None:gathered.append((evt,rows,i))
 except Exception as e:errors.append({'symbol':sym,'type':type(e).__name__,'message':str(e)[:120]})

# Fixed exit at original +15m and entry-relative +5,+10m.
# Entry at checkpoint close, with unfavorable spread/slippage as scenario cost (no L2 order book).
# Percentages below are price-return % not leveraged ROI.
def stats(vals):
 if not vals:return {'n':0}
 return {'n':len(vals),'mean_pct':round(statistics.mean(vals),4), 'median_pct':round(statistics.median(vals),4), 'positive':sum(x>0 for x in vals),'positive_pct':round(sum(x>0 for x in vals)/len(vals)*100,2)}
def netret(rows,i,sign,entry_offset,exit_offset,roundtrip_cost):
 if i+exit_offset>=len(rows) or exit_offset<=entry_offset:return None
 base=rows[i+entry_offset]['c']; final=rows[i+exit_offset]['c']
 if base<=0:return None
 return sign*100*(final/base-1)-roundtrip_cost
cases={'optimistic':.10,'base':.14,'stress':.22}
# .10 = taker .05 each side, no spread/slip; .14 = .10 fees+.02 spread+.02 slip; .22 = .10+.04+.08
output={'schema':'binance1_entry_economics_40_v1','asof_ms':at,'symbols':len(symbols),'n_events':len(gathered),'expected_prior':old['all']['episode_count'], 'errors':errors, 'fees_note':'Scenario: taker fee 0.05% per side; base additional spread 0.02% roundtrip + slippage 0.02%; stress additional spread 0.04% + slippage 0.08%. Execution/latency are modeled, not observed.', 'cases':{}}
for scen,cost in cases.items():
 result={}
 for cp in (0,1,3,5):
  for group in (['ALL'] if cp==0 else ['ALL','CONTINUE_OBSERVE','PENDING_RECHECK','INVALIDATE_RESEARCH']):
   sample=[(evt,rows,i) for evt,rows,i in gathered if cp==0 or group=='ALL' or evt['checks'][str(cp)]['state']==group]
   record={}
   for horizon,end_offset in [('origin_15m',15),('post_entry_5m',cp+5),('post_entry_10m',cp+10)]:
    vals=[netret(rows,i,1 if evt['direction']=='LONG' else -1,cp,end_offset,cost) for evt,rows,i in sample]
    record[horizon]=stats([x for x in vals if x is not None])
   result[f'{cp}m_{group}']=record
 output['cases'][scen]=result
# Cost independent of holding period, mark only as approximation.
path='research/results/BINANCE1_EARLY_ENTRY_ECONOMICS_40COIN_20261124.json'
with open(path,'w') as f:json.dump(output,f,ensure_ascii=False,indent=2)
print('RESULT_FILE',path,'EVENTS',len(gathered),'EXPECTED',old['all']['episode_count'],'ERRORS',errors)
for key, rec in output['cases']['base'].items():
 if key in ('0m_ALL','1m_CONTINUE_OBSERVE','3m_CONTINUE_OBSERVE','5m_CONTINUE_OBSERVE','5m_INVALIDATE_RESEARCH'):
  print(key,'origin15',rec['origin_15m'],'post5',rec['post_entry_5m'])
