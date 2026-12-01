"""Fixed-rule retrospective replay; no orders, notifications or account calls."""
import json, statistics, requests, hashlib
from collections import defaultdict, Counter
from pathlib import Path
from scanner.extreme_momentum_v1 import MS
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.market_breadth_shadow_v1 import snapshot,classify
from scanner.pre_trigger_shadow_v1 import inspect_pre_trigger
from scanner.early_motion_shadow_v1 import inspect_early
from scanner.scalp_preparation_shadow_v1 import inspect_preparation

def main():
 s=requests.Session(); universe=json.load(open('run/signal_center/status.json'))['selected_symbols']
 at=int(s.get('https://fapi.binance.com/fapi/v1/time',timeout=10).json()['serverTime'])//MS*MS
 start=at-1440*MS; histories={}; errors={}; requests_count=1; digests={}
 # 135 warmup minutes, 24h candidate window; trailing 15m censored.
 for sym in sorted(set(universe)|{'BTCUSDT','ETHUSDT'}):
  try:
   raw=[]
   for begin,end in [(start-135*MS,start+650*MS),(start+650*MS,at)]:
    requests_count+=1
    r=s.get('https://fapi.binance.com/fapi/v1/klines',params={'symbol':sym,'interval':'1m','startTime':begin,'endTime':end-1,'limit':1000},timeout=12);r.raise_for_status();raw.extend(r.json())
   rows=parse_closed_klines(raw,asof_ms=at)
   if len(rows)!=1575 or rows[0]['t']!=start-135*MS or rows[-1]['t']+MS!=at:raise ValueError('incomplete history')
   histories[sym]=rows;digests[sym]=hashlib.sha256(json.dumps(raw,separators=(',',':')).encode()).hexdigest()
  except Exception as e:errors[sym]=str(e)[:160]
 print('DATA',len(histories),'errors',errors,'requests',requests_count,flush=True)
 events=[]; prep={}; last={}; regimes=Counter()
 for i in range(89,1575):
  t=start-135*MS+(i+1)*MS
  if i>=134:
   ctx=snapshot({sym:rows[i-60:i+1] for sym,rows in histories.items()},universe,close_ms=t)
   regimes[ctx.get('direction','UNVERIFIED')]+=1
  for sym in universe:
   if sym not in histories:continue
   rows=histories[sym]; prefix=rows[max(0,i-89):i+1]
   p=inspect_preparation(sym,prefix,observed_at_ms=t)
   if p['state']=='PREPARATION_SHADOW':prep.setdefault(sym,[]).append((t,p['direction'],p['mode']))
   if i<134:continue
   recent=[v for v in prep.get(sym,[]) if 5*MS<=t-v[0]<=45*MS]
   pp=recent[-1] if recent else None
   pre=inspect_pre_trigger(sym,prefix,close_ms=t,context=ctx,preparation={'close_ms':pp[0],'direction':pp[1],'mode':pp[2]} if pp else None)
   early=inspect_early(sym,prefix,observed_at_ms=t)
   for typ,x,valid in [('PRE',pre,'PRE_TRIGGER_SHADOW'),('EARLY',early,'EARLY_CANDIDATE_SHADOW')]:
    if x['state']!=valid:continue
    d=x['direction']; key=(sym,d,typ)
    # Same 15m cooldown for fair episode comparison; keep raw hits separately.
    accepted=t-last.get(key,0)>=15*MS
    if accepted:last[key]=t
    sign=1 if d=='LONG' else -1; price=rows[i]['c']; outcomes={}
    for h in (1,3,5,10,15):
     fut=rows[i+1:i+1+h]
     if len(fut)!=h:continue
     ret=sign*100*(fut[-1]['c']/price-1)
     extremes=[sign*100*(b[k]/price-1) for b in fut for k in ('h','l')]
     outcomes[str(h)]={'gross':ret,'mfe':max(extremes),'mae':min(extremes)}
    events.append(dict(symbol=sym,t=t,direction=d,type=typ,accepted=accepted,market=classify(ctx,sym,d),regime=ctx.get('direction','UNVERIFIED'),prep=pp[2] if pp and pp[1]==d else 'OPPOSITE' if pp else 'NONE',strict=any(30*MS<=t-v[0]<=45*MS and v[1]==d for v in recent),price=price,outcomes=outcomes))
  if i%300==0:print('REPLAY',i,len(events),flush=True)
 # Match accepted PRE episodes to raw EARLY hits, and accepted EARLY to preceding raw PRE.
 by=defaultdict(list)
 for e in events:by[e['symbol'],e['direction'],e['type']].append(e['t'])
 for e in events:
  if e['type']=='PRE':
   matches=[(t-e['t'])//MS for t in by[e['symbol'],e['direction'],'EARLY'] if 0<=t-e['t']<=15*MS]
   e['next_early_min']=min(matches) if matches else None
  else:
   matches=[(e['t']-t)//MS for t in by[e['symbol'],e['direction'],'PRE'] if 0<=e['t']-t<=15*MS]
   e['prior_pre_min']=max(matches) if matches else None
 def stats(group):
  out={'n':len(group)}
  for h in (1,3,5,10,15):
   a=[e['outcomes'][str(h)] for e in group if str(h) in e['outcomes']]
   v=[x['gross']-.14 for x in a]
   out[str(h)]={'n':len(v),'net':round(statistics.mean(v),4) if v else None,'wins':sum(z>0 for z in v),'mfe':round(statistics.mean(x['mfe'] for x in a),4) if a else None,'mae':round(statistics.mean(x['mae'] for x in a),4) if a else None}
  return out
 accepted=[e for e in events if e['accepted']]
 pre=[e for e in accepted if e['type']=='PRE']; early=[e for e in accepted if e['type']=='EARLY']
 groups={'PRE_ALL':pre,'EARLY_ALL':early,'PRE_ALIGNED':[e for e in pre if e['market']=='ALIGNED'],'PRE_COUNTER_RELATIVE':[e for e in pre if e['market']=='COUNTER_RELATIVE_STRENGTH'],'PRE_COUNTER_WEAK':[e for e in pre if e['market']=='COUNTER_WEAK'],'PRE_NEUTRAL':[e for e in pre if e['market']=='NEUTRAL'],'PRE_PREPARED':[e for e in pre if e['prep'] in ('TREND_CONTINUATION','EARLY_REVERSAL')],'PRE_ALIGNED_PREPARED':[e for e in pre if e['market']=='ALIGNED' and e['prep'] in ('TREND_CONTINUATION','EARLY_REVERSAL')],'PRE_STRICT':[e for e in pre if e['strict']]}
 for d in ('LONG','SHORT'):
  for typ,arr in [('PRE',pre),('EARLY',early)]:groups[typ+'_'+d]=[e for e in arr if e['direction']==d]
 # Censor matching where 15m future unavailable.
 eligible=[e for e in pre if '15' in e['outcomes']]
 leads=Counter(e['next_early_min'] for e in eligible)
 prior=Counter(e['prior_pre_min'] for e in early)
 result={'start_ms':start,'end_ms':at,'universe':universe,'errors':errors,'requests':requests_count,'digests':digests,'regimes':dict(regimes),'raw_counts':dict(Counter(e['type'] for e in events)),'summary':{k:stats(v) for k,v in groups.items()},'pre_to_early':dict(leads),'early_to_pre':dict(prior),'events':events,'cost_pct':.14,'orders':0,'ready':False}
 path=Path('research/results/BINANCE1_PRE_TRIGGER_24H_20261124.json');path.write_text(json.dumps(result,indent=2))
 print('RESULT',path,'regimes',regimes,'raw',result['raw_counts'],'pre_to_early',leads,'early_to_pre',prior,flush=True)
 for k,v in result['summary'].items():print(k,v['n'],[(h,v[h]['net'],v[h]['wins'],v[h]['n']) for h in ('1','3','5','10','15')],flush=True)
if __name__=='__main__':main()
