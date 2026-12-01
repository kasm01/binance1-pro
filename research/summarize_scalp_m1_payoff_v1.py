"""Fixed pilot comparisons. No test-day access. Descriptive, not selection."""
import json,statistics as st
from pathlib import Path
from collections import Counter
R=Path('research/results/scp_dummy').parent/'scalp_m1_payoff_pilot_v1'
status=json.loads((R/'batch_status.json').read_text())
assert len(status)==10 and all(x['rc']==0 for x in status)
a=[]
for s in status:
 x=json.loads((R/(s['symbol']+'.json')).read_text());assert x['day']=='2026-11-15' and x['order_authorized'] is False
 a.extend(x['results'])
common=[x for x in a if all(x['outcomes'][h] is not None for h in ('60','300'))]
def stats(a,h,extra=0):
 v=[x['outcomes'][h]['roi']-extra for x in a]
 w=sum(x for x in v if x>0);l=-sum(x for x in v if x<0)
 return dict(n=len(v),mean=st.mean(v) if v else None,wins=sum(x>0 for x in v),losses=sum(x<0 for x in v),pf=w/l if l else None,worst=min(v,default=None),reasons=dict(Counter(x['outcomes'][h]['reason'] for x in a)))
filters={'BASE':lambda x:True,'STOP10':lambda x:x['prob'][1]<=.1,'STOP20':lambda x:x['prob'][1]<=.2,'ARM40':lambda x:x['prob'][0]>=.4,'ARM40_STOP20':lambda x:x['prob'][0]>=.4 and x['prob'][1]<=.2,'TIME40':lambda x:x['prob'][2]<=.4}
result={'expected':len(a),'common':len(common),'all':{},'coins':{},'regimes':{},'order_authorized':False}
for name,fn in filters.items():
 b=[x for x in common if fn(x)]
 result['all'][name]={h:dict(base=stats(b,h),stress=stats(b,h,.16)) for h in ('60','300')}
 print('FILTER',name,json.dumps(result['all'][name]))
for s in status:
 sym=s['symbol'];b=[x for x in common if x['symbol']==sym]
 result['coins'][sym]={name:stats([x for x in b if filters[name](x)],'300') for name in ('BASE','TIME40')}
 print('COIN',sym,json.dumps(result['coins'][sym]))
for d in ('LONG','SHORT'):
 for reg in (-1,1):
  b=[x for x in common if x['direction']==d and x['regime']==reg]
  result['regimes'][f'{d}:{reg}']={name:stats([x for x in b if filters[name](x)],'300') for name in ('BASE','TIME40')}
  print('REGIME',d,reg,json.dumps(result['regimes'][f'{d}:{reg}']))
result['notes']='Same calibration day as pilot scoring; overlapping independent events, fixed .28/.44 ROI costs, no portfolio execution, descriptive thresholds previously inspected on QNT.'
(R/'summary_v1.json').write_text(json.dumps(result,indent=2,allow_nan=False))
print('DONE',len(a),len(common))
