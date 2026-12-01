"""Pilot label feasibility dataset; no model fit, no order authority.
Prior SCORE must precede first micro observation in journal order.
No future-bar features. Missing prior context excluded.
"""
import json,gzip,math,statistics as st
from pathlib import Path
from collections import Counter,defaultdict
from scanner.scalp_barrier_label_v1 import label
R=Path('research/results')
P=R/'pilot_live_paper_runs/1795719129483_88ea8d14/events.jsonl'
PROFILES={'M1':(.75,60),'M2':(1.,180),'M3':(1.25,300),'M4':(2.,600),'M5':(2.,900)}
prior={};seen=set();rows=[];missing=Counter();streams={}
for x in map(json.loads,P.open()):
 z=x['payload']
 if x['event']=='SCORE':
  prior[z['symbol'],z['t'],z['direction']]=z
 if x['event']!='MICRO_OBSERVATION':continue
 key=z['symbol'],z['minute'],z['direction']
 if key in seen:continue
 seen.add(key)
 a=prior.get(key)
 if not a:missing['PRIOR_CONTEXT']+=1;continue
 s,t,d=key
 if s not in streams:streams[s]=json.load(gzip.open(R/'pilot_paper_micro_cache_v1'/(s+'.json.gz'),'rt'))['raw']
 # Observed micro values and preceding closed-minute model score only.
 f=dict(seconds=z['seconds'],flow=z['flow'],quality=z['quality'],ret_pct=z['ret_pct'],retrace=z['retrace'],body=z['body'],noise=a['noise'],prior_score=a['score'],prior_threshold=a['threshold'],prior_armed=int(a['armed']),regime=a['regime'])
 if not all(math.isfinite(v) for v in f.values()):missing['NONFINITE']+=1;continue
 labels={p:label(streams[s],z['observed_ms'],d,a['noise'],stop,horizon) for p,(stop,horizon) in PROFILES.items()}
 rows.append(dict(symbol=s,direction=d,minute=t,observed_ms=z['observed_ms'],features=f,labels=labels))
summary={}
for p in PROFILES:
 summary[p]=dict(Counter(x['labels'][p]['state'] for x in rows))
 print(p,summary[p],flush=True)
groups={}
for d in ('LONG','SHORT'):
 for r in (-1,1):
  g=[x for x in rows if x['direction']==d and x['features']['regime']==r]
  groups[d+':'+str(r)]={p:dict(Counter(x['labels'][p]['state'] for x in g)) for p in PROFILES}
print('GROUPS',json.dumps(groups))
print('COVERAGE',len(seen),len(rows),dict(missing))
out=dict(schema='scalp.barrier.pilot.v1',expected=len(seen),usable_context=len(rows),missing=dict(missing),profiles=PROFILES,summary=summary,groups=groups,rows=rows,order_authorized=False,training_authorized=False,notes='One 30m sample, overlapping events. Not sufficient for training. Prior closed-minute SCORE verified by journal order. No full 19-feature history in this journal. Gross first-passage ARM floor includes cost; not realized net profit.')
(R/'BINANCE1_SCALP_BARRIER_PILOT_V1.json').write_text(json.dumps(out,indent=2,allow_nan=False))
