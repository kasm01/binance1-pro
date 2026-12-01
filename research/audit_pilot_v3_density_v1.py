"""Replay causal density evidence on immutable live V3 candidate journal."""
import json,statistics
from pathlib import Path
from collections import Counter
from itertools import groupby
from scanner.candidate_density_shadow_v1 import CandidateDensity
from scanner.pilot_signal_only_v1 import PILOT
R=Path('research/results')
p=R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl'
events=[x['payload'] for x in map(json.loads,p.open()) if x['event']=='CANDIDATE']
d=CandidateDensity(PILOT);rows=[]
# Receipt time, not exchange cutoff; never count a not-yet-observed candidate.
def key(e):
 phase=e['evidence']['phase']['state']
 return (e['symbol'],e['direction'],'REVERSAL' if phase=='REVERSAL_ATTEMPT' else 'CONTINUATION' if phase=='CONTINUATION_IMPULSE' else 'NEUTRAL')
for t,g in groupby(sorted(events,key=lambda e:e['observed_ms']),key=lambda e:e['observed_ms']):
 a=list(g);z=d.observe_batch(t,list(dict.fromkeys(key(e) for e in a)))
 for e in a:rows.append(dict(symbol=e['symbol'],direction=e['direction'],observed_ms=t,phase=e['evidence']['phase']['state'],density=z[key(e)]))
r=[e['density']['threshold_multiplier'] for e in rows]
print('DENSITY',len(rows),'MIN',min(r),'MEDIAN',statistics.median(r),'MAX',max(r),'GE_1.10',sum(x>=1.1 for x in r))
(R/'BINANCE1_PILOT_V3_DENSITY_20261125.json').write_text(json.dumps(dict(rows=rows,notes='Cold start, raw candidate counts only; lifecycle mapping is proxy; no model-score threshold comparison or profitability claim.',order_authorized=False),indent=2))
