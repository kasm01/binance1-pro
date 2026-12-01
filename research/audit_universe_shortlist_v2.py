"""Research shortlist, current public liquidity snapshots, no live changes."""
import json,time,requests
from pathlib import Path
R=Path('research/results')
hist=json.load(open(R/'BINANCE1_BTC_INDEPENDENT_UNIVERSE_20261125.json'))['rows']
h={x['symbol']:x for x in hist}
s=requests.Session()
def get(p):
 r=s.get('https://fapi.binance.com/fapi/v1/'+p,timeout=12);r.raise_for_status();return r.json()
info=get('exchangeInfo');tick=get('ticker/24hr');book=get('ticker/bookTicker')
eligible={x['symbol'] for x in info['symbols'] if x.get('status')=='TRADING' and x.get('contractType')=='PERPETUAL' and x.get('quoteAsset')=='USDT' and x.get('baseAsset') not in {'USDT','USDC','FDUSD','TUSD','BUSD'}}
q={x['symbol']:x for x in book}
ranked=sorted((x for x in tick if x['symbol'] in eligible),key=lambda x:-float(x['quoteVolume']))
live=set(json.load(open('run/signal_center/status.json'))['selected_symbols'])
out=[]
for i,x in enumerate(ranked,1):
 sym=x['symbol']
 if not (sym in h or sym in live or 15<i<=100):continue
 try:
  a=q[sym];bid=float(a['bidPrice']);ask=float(a['askPrice']);depth=min(bid*float(a['bidQty']),ask*float(a['askQty']));spread=10000*(ask-bid)/((ask+bid)/2)
  vol=float(x['quoteVolume'])
 except (KeyError,ValueError,ZeroDivisionError):continue
 reasons=[]
 if i<=15:reasons.append('prior_top15_exclusion')
 if vol<5e6:reasons.append('volume_below_5m')
 if not 0<=spread<=5:reasons.append('spread_above_5bps')
 if depth<100:reasons.append('top_depth_below_100')
 z=h.get(sym)
 if z:
  a=z['train'];b=z['test']
  if max(abs(a['corr']),abs(b['corr']))>.7:reasons.append('btc_correlation')
  if min(a['flat_move_pct'],b['flat_move_pct'])<3:reasons.append('low_independent_frequency')
  score=z['score']
 else:score=None
 status='LIQUIDITY_OR_HISTORY_FAIL' if reasons else 'HISTORICAL_CANDIDATE' if z else 'NEEDS_HISTORY'
 out.append(dict(symbol=sym,rank=i,volume=vol,spread=spread,depth=depth,status=status,reasons=reasons,score=score,history=z,live=sym in live))
for state in ('HISTORICAL_CANDIDATE','NEEDS_HISTORY','LIQUIDITY_OR_HISTORY_FAIL'):
 rows=sorted([x for x in out if x['status']==state],key=lambda x:-(x['score'] or 0))
 print(state,len(rows),flush=True)
 for x in rows[:40]:
  print(x['symbol'],x['rank'],round(x['spread'],2),round(x['depth']),round(x['volume']/1e6,1),x['reasons'],flush=True)
(R/'BINANCE1_UNIVERSE_SHORTLIST_V2_20261125.json').write_text(json.dumps(dict(asof=int(time.time()*1000),rows=out,order_authorized=False,notes='Single current book snapshot; provisional thresholds for research, not executable guarantees'),indent=2))
