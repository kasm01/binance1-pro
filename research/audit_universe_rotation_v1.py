"""Current liquidity snapshot for research, not a production universe change."""
import json,requests
from pathlib import Path
ROOT=Path('research/results')
def main():
 src=json.loads((ROOT/'BINANCE1_PRE_TRIGGER_24H_20261124.json').read_text())
 live=json.load(open('run/signal_center/status.json'))
 session=requests.Session()
 def get(path):
  r=session.get('https://fapi.binance.com/fapi/v1/'+path,timeout=15);r.raise_for_status();return r.json()
 info=get('exchangeInfo');tick=get('ticker/24hr');book=get('ticker/bookTicker')
 eligible={x['symbol']:x for x in info['symbols'] if x.get('status')=='TRADING' and x.get('contractType')=='PERPETUAL' and x.get('quoteAsset')=='USDT' and x.get('baseAsset') not in {'USDT','USDC','FDUSD','TUSD','BUSD'}}
 quotes={x['symbol']:x for x in book}
 ranked=sorted([x for x in tick if x['symbol'] in eligible],key=lambda x:-float(x['quoteVolume']))
 out=[]
 for rank,x in enumerate(ranked,1):
  sym=x['symbol'];q=quotes.get(sym,{})
  try:
   bid,ask=float(q['bidPrice']),float(q['askPrice']);spread=10000*(ask-bid)/((ask+bid)/2)
   depth=min(bid*float(q['bidQty']),ask*float(q['askQty']))
  except (KeyError,ValueError,ZeroDivisionError):continue
  vol=float(x['quoteVolume']); onboard=eligible[sym].get('onboardDate')
  out.append({'symbol':sym,'rank':rank,'quote_volume':vol,'spread_bps':spread,'top_quote_min_usdt':depth,'onboard_ms':onboard,'in_live':sym in live['selected_symbols'],'in_research':sym in src['universe']})
 # Preserve top 15 exclusion as requested in earlier design. Snapshot only.
 candidates=[r for r in out if 15<r['rank']<=95 and not r['in_live'] and not r['in_research'] and r['quote_volume']>=5e6 and 0<=r['spread_bps']<=5 and r['top_quote_min_usdt']>=1000]
 candidates.sort(key=lambda r:(r['spread_bps'],-r['quote_volume']))
 result={'api_calls':3,'research_only':True,'live_only':sorted(set(live['selected_symbols'])-set(src['universe'])),'research_only_symbols':sorted(set(src['universe'])-set(live['selected_symbols'])),'live': [r for r in out if r['in_live']],'alternatives':candidates[:15]}
 (ROOT/'BINANCE1_UNIVERSE_ROTATION_20261124.json').write_text(json.dumps(result,indent=2))
 print('LIVE_ONLY',result['live_only'],'RESEARCH_ONLY',result['research_only_symbols'])
 print('WIDE_SPREAD',[(r['symbol'],round(r['spread_bps'],2),round(r['top_quote_min_usdt'])) for r in sorted(result['live'],key=lambda x:-x['spread_bps'])[:10]])
 print('ALTERNATIVES',[(r['symbol'],r['rank'],round(r['quote_volume']/1e6,1),round(r['spread_bps'],2),round(r['top_quote_min_usdt'])) for r in result['alternatives']])
if __name__=='__main__':main()
