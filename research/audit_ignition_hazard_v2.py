import json,gzip,bisect,statistics
from pathlib import Path
from scanner.ignition_hazard_shadow_v2 import IgnitionHazard
from scanner.micro_sniper_signal_shadow_v1 import inspect
R=Path('research/results');MS=60000
src=json.load(open(R/'BINANCE1_MOVEMENT_LOOKBACK_MICRO_20261125.json'))['events']
windows={}
for p in R.glob('MICRO_RAW_*.json.gz'):
 _,_,sym,t=p.stem.replace('.json','').split('_');t=int(t)
 windows.setdefault(sym,[]).append((t-5*MS,t+7*MS,json.load(gzip.open(p,'rt'))))
g=IgnitionHazard();out=[]
for e in sorted(src,key=lambda e:e['t']):
 t=e['t'];m=t//MS*MS;s=e['symbol'];sec=(t-m)//1000
 w=next(r for a,b,r in windows[s] if a<=m and m+MS<=b)
 c=inspect(w,m,sec,e['direction'],coverage_verified=True)
 assert c['state']=='MICRO_CANDIDATE' and c['close_ms']==t
 z=dict(e['lookback'],close_ms=m)
 a=g.observe(s,c,z);out.append(dict(symbol=s,t=t,direction=e['direction'],state=a['state'],net=e['net'],reason=a.get('reason')))
summary={}
for state in sorted({'ALL'}|{e['state'] for e in out}):
 v=[e['net'] for e in out if state=='ALL' or e['state']==state]
 summary[state]=dict(n=len(v),mean=statistics.mean(v),wins=sum(x>0 for x in v))
print('SUMMARY',summary)
for e in out:print(e)
(R/'BINANCE1_IGNITION_HAZARD_V2_20261125.json').write_text(json.dumps(dict(events=out,summary=summary,order_authorized=False,notes='same selected sample; thresholds exploratory; no fresh validation'),indent=2))
