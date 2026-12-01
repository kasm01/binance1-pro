"""Descriptive development audit of early candidate progression.
Profile overlap is retrospective; only strictly later observed times count as progression.
No test, no orders, no claim that future membership is known at entry.
"""
import collections,json,hashlib,statistics
from pathlib import Path
O=Path('research/results/micro_sniper_early_v3')
D=Path('research/results/BINANCE1_V572_PROGRESSION_V1.json')
def stat(rows):
 y=[r['profiles']['ULTRA_EARLY']['payoff']['roi'] for r in rows if r['profiles']['ULTRA_EARLY']['payoff']['state']=='MEASURED']
 return dict(n=len(rows),valid=len(y),mean=statistics.mean(y) if y else None,wins=sum(x>0 for x in y),stress=statistics.mean(y)-.16 if y else None)
def audit(rows):
 out=dict(total=stat(rows),progression={},cuts={},flow={},noise={},extension={})
 for p in ('EARLY','BALANCED','BASE_FAST','BASE'):
  groups=collections.defaultdict(list)
  for e in rows:
   u=e['profiles']['ULTRA_EARLY'];v=e['profiles'].get(p)
   k='absent' if v is None else 'later' if v['observed_ms']>u['observed_ms'] else 'same' if v['observed_ms']==u['observed_ms'] else 'earlier'
   groups[k].append(e)
  out['progression'][p]={k:stat(v) for k,v in groups.items()}
 for name,fn,edges in [('cuts',lambda e:e['profiles']['ULTRA_EARLY']['seconds'],[0,3,10,20,36]),('flow',lambda e:e['profiles']['ULTRA_EARLY']['flow'],[.30,.45,.60,.80,1.000001]),('noise',lambda e:e['noise'],[0,.10,.20,.40,100]),('extension',lambda e:e['profiles']['ULTRA_EARLY']['ret']/e['noise'],[0,.25,.5,1.,2.,10000])]:
  for i,(lo,hi) in enumerate(zip(edges,edges[1:])):
   v=[e for e in rows if lo<=fn(e)<hi or (name=='cuts' and i==len(edges)-2 and fn(e)==hi)]
   out[name][f'{lo}:{hi}']=dict(**stat(v),base_overlap=sum('BASE' in e['profiles'] for e in v),base_fast_later=sum('BASE_FAST' in e['profiles'] and e['profiles']['BASE_FAST']['observed_ms']>e['profiles']['ULTRA_EARLY']['observed_ms'] for e in v))
 return out
def main():
 m=json.loads((O/'summary_v3.json').read_text());assert m['complete'] and not m['test_used']
 rows=[]
 for x in m['coins']:
  p=O/f"{x['symbol']}-{m['day']}.json";assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256']
  d=json.loads(p.read_text());assert not d['order_authorized']
  rows.extend(dict(e,symbol=x['symbol']) for e in d['results'] if 'ULTRA_EARLY' in e['profiles'])
 assert len(rows)==9534
 out=dict(scope='single calibration day; retrospective profile overlap, descriptive bins, no threshold selection',aggregate=audit(rows),by_strategy={f'{d}_{g}':audit([e for e in rows if e['direction']==d and e['regime']==g]) for d in ('LONG','SHORT') for g in (-1,1)},test_used=False,order_authorized=False)
 p=D.with_suffix('.tmp');p.write_text(json.dumps(out,indent=2,allow_nan=False));p.replace(D)
 print(json.dumps(out['aggregate'],indent=2),flush=True)
if __name__=='__main__':main()
