"""Replay original live candidate minute with public trades and as-of closed bars.
No historical book trace available. No future-informed candidate decisions."""
import json,time,requests
from scanner.movement_lifecycle_shadow_v1 import inspect_phase
from pathlib import Path
from scanner.pilot_context_hazard_v1 import market_context,snapshot,hazard20,hazard30,absorption
from scanner.pilot_signal_only_v1 import PILOT
from scanner.shared_market_snapshot_v1 import parse_closed_klines
R=Path('research/results');source=json.load(open(R/'BINANCE1_PILOT_LIVE_SMOKE_20261125.json'))['candidates'];m=source[0]['t']//60000*60000
assert all(c['t']//60000*60000==m for c in source)
s=requests.Session();hist={};trades={};calls=0
def get(path,params):
 global calls
 calls+=1;r=s.get('https://fapi.binance.com/fapi/v1/'+path,params=params,timeout=10);r.raise_for_status();time.sleep(.25);return r.json()
for sym in PILOT:
 raw=get('klines',dict(symbol=sym,interval='1m',startTime=m-45*60000,endTime=m-1,limit=45))
 hist[sym]=parse_closed_klines(raw,asof_ms=m)
 assert len(hist[sym])==45
 raw=get('aggTrades',dict(symbol=sym,startTime=m,endTime=m+35999,limit=1000))
 if len(raw)>=1000:raise ValueError('trade cap '+sym)
 assert all(b['a']==a['a']+1 for a,b in zip(raw,raw[1:]))
 trades[sym]=[(x['T'],float(x['p']),float(x['q']),x['m']) for x in raw]
out=[]
for c in source:
 sym,d=c['symbol'],c['direction'];sec=(c['t']-m)//1000
 ctx=market_context(hist,sym,d,m,PILOT)
 p=hist[sym][-1];opp=(p['c']<p['o']) if d=='LONG' else (p['c']>p['o'])
 a,b,z=[snapshot(trades[sym],m,k,d,True) for k in (5,20,30)]
 h=hazard20(a,b,opp);h30=hazard30(h,b,z);ab=absorption(b,z)
 peers=[]
 for other in PILOT:
  if other==sym:continue
  x=snapshot(trades[other],m,sec,d,True)
  if x:peers.append(x['ret_pct'])
 micro=dict(peer_count=len(peers),aligned=sum(v>=.10 for v in peers),opposed=sum(v<=-.10 for v in peers))
 row=dict(symbol=sym,direction=d,seconds=sec,context=ctx,micro_peers=micro,s5=a,s20=b,s30=z,hazard20=h,hazard30=h30,absorption=ab,previous_opposing=opp,order_authorized=False)
 row['lifecycle']={str(k):inspect_phase(hist[sym],trades[sym],m,k,d,True) for k in (5,10,15,20,30,36)}
 out.append(row);print(sym,'5m',ctx['state'],round(ctx.get('relative_pct',0),3),'micro',micro,'20/30',h['state'],h30['state'],ab['state'],flush=True)
(R/'BINANCE1_PILOT_LIFECYCLE_REPLAY_20261125.json').write_text(json.dumps(dict(rows=out,calls=calls,notes='Historical trade proxy; peer event arrival times unavailable; 20/30 evidence only as of respective cutoff; no book trace'),indent=2))
print('DONE',calls,flush=True)
