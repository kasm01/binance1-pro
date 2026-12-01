"""Selected fixed-entry exit ablation, development only. No orders."""
import collections,datetime as dt,gzip,hashlib,json,math,statistics,zipfile,bisect
from pathlib import Path
from scanner.scalp_net_roi_label_v1 import payoff
from scanner.scalp_fixed_tp_shadow_v1 import fixed_payoff
from scanner.micro_sniper_threshold_shadow_v3 import geometry,passes,CUTS
from research.build_scalp_archive_dataset_v2 import archive,DAY
from research.audit_final_scalp_portfolio_v1 import simulate
R=Path('research/results/scalp_archive_dataset_v2');F=Path('research/results/scalp_net_roi_dataset_v1')
I=Path('research/results/BINANCE1_STRICT_SNIPER_PORTFOLIO_V1.json')
O=Path('research/results/BINANCE1_STRICT_FIXED_TP035_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 a=json.loads(I.read_text());assert not a['order_authorized'] and not a['test_used']
 def key(e):return e['symbol'],e['direction'],e['observed_ms']
 base={key(e):e for e in a['profiles']['Q0.992']['normal']['trades']}
 strict={key(e) for e in a['profiles']['Q0.997']['normal']['trades']}
 assert len(base)==117 and len(strict)==62 and strict<=set(base)
 groups=collections.defaultdict(list)
 for k,e in base.items():
  d=dt.datetime.fromtimestamp(e['observed_ms']/1000,dt.timezone.utc).date().isoformat()
  groups[e['symbol'],d].append(e)
 sm=json.loads((R/'full_batch_status_v2.json').read_text());fm=json.loads((F/'batch_status.json').read_text())
 sources={(e['symbol'],e['day']):e for e in sm['results']};financial={(e['symbol'],e['day']):e for e in fm['results']}
 results=[]
 # fixed engineering variants, same 300s horizon, identical tick fill proxy
 variants={'BASE':(.75,300)}
 for (s,d),ee in sorted(groups.items()):
  name=f'{s}-{d}.jsonl.gz';p=R/name;q=F/name
  assert sha(p)==sources[s,d]['dataset_sha256'] and sha(q)==financial[s,d]['payoff_sha256']
  lookup={key(e):e for e in ee};ref={}
  with gzip.open(p,'rt') as f:
   for e in map(json.loads,f):
    if key(e) in lookup:assert e['split']=='calibration';ref[key(e)]=e
  assert len(ref)==len(ee)
  windows=[(e['observed_ms']//60000*60000,e['observed_ms']+317000,key(e)) for e in ee]
  buffers={k:[] for _,_,k in windows};buf,digest=archive(s,d);assert digest==sources[s,d]['archive_sha256']
  day=int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  last=None;windows.sort();active=[];j=0
  with zipfile.ZipFile(buf) as z:
   n=z.namelist()[0];assert z.getinfo(n).file_size<=1200*1024*1024
   with z.open(n) as f:
    for i,line in enumerate(f):
     v=line.decode().strip().split(',')
     if i==0 and v[0]=='agg_trade_id':continue
     assert len(v)==7 and v[0].isdigit() and v[6].lower() in ('true','false')
     r=(int(v[0]),int(v[5]),float(v[1]),float(v[2]),v[6].lower()=='true')
     assert day<=r[1]<day+DAY and all(math.isfinite(x) and x>0 for x in r[2:4])
     assert last is None or (r[0]==last[0]+1 and r[1]>=last[1]);last=r
     while j<len(windows) and windows[j][0]<=r[1]:active.append(windows[j]);j+=1
     active=[w for w in active if r[1]<=w[1]]
     for _,_,k in active:buffers[k].append(r)
  for k,e in lookup.items():
   z=ref[k];obs=e['observed_ms'];direction=e['direction'];noise=z['features']['noise'];w=buffers[k]
   outcomes={p:payoff(w,obs,direction,noise,stop,h) for p,(stop,h) in variants.items()}
   v=outcomes['BASE'];assert v['state']=='MEASURED' and abs(v['roi']-e['roi'])<1e-9 and v['exit_ms']==e['exit_ms'] and v['reason']==e['reason']
   outcomes['TP035']=fixed_payoff(w,obs,direction)
   # Retrospective early timing counterfactual: original strict selection only known later.
   # Never interpret earlier entry as deployable admission.
   minute=obs//60000*60000;ts=[r[1] for r in w]
   timing={}
   for name,ret,flow in [('TP035_FAST',.10,.20),('TP035_EARLY075',.075,.20)]:
    earlier=obs
    for sec in CUTS:
     cut=minute+sec*1000
     if cut>obs:break
     i=bisect.bisect_left(ts,cut)
     if i>=len(ts) or ts[i]>cut+3000 or ts[i]>=obs:continue
     m=geometry([(r[1],r[2],r[3],r[4]) for r in w[:i]],minute,sec,True)
     if passes(m[direction],ret,flow):earlier=ts[i];break
    timing[name]=earlier;outcomes[name]=fixed_payoff(w,earlier,direction)
   results.append(dict(symbol=s,day=e['day'],direction=direction,observed_ms=obs,strict=k in strict,regime=z['regime'],timing=timing,outcomes=outcomes))
  print('GROUP',s,d,len(ee),'progress',len(results),flush=True)
 assert len(results)==117
 out={}
 for group,rr in [('Q0.992',results),('Q0.997',[e for e in results if e['strict']])]:
  out[group]={}
  for p in list(variants)+['TP035','TP035_FAST','TP035_EARLY075']:
   common=[e for e in rr if e['outcomes'][p]['state']=='MEASURED']
   rows=[dict(symbol=e['symbol'],day=e['day'],direction=e['direction'],observed_ms=e['timing'].get(p,e['observed_ms']),payoff=e['outcomes'][p]) for e in common]
   r=simulate(rows);stress=simulate(rows,.16)
   v=[e['outcomes'][p]['roi'] for e in common];b=[e['outcomes']['BASE']['roi'] for e in common]
   out[group][p]=dict(coverage=len(common),earlier=sum(e['timing'].get(p,e['observed_ms'])<e['observed_ms'] for e in common),mean_lead_s=statistics.mean([(e['observed_ms']-e['timing'].get(p,e['observed_ms']))/1000 for e in common]) if common else None,wins=sum(x>0 for x in v),losses=sum(x<0 for x in v),mean=statistics.mean(v) if v else None,base_common_mean=statistics.mean(b) if b else None,rescued=sum(x>0 and y<0 for x,y in zip(v,b)),spoiled=sum(x<0 and y>0 for x,y in zip(v,b)),portfolio={k:x for k,x in r.items() if k!='trades'},stress_net=stress['net'])
   print(group,p,json.dumps(out[group][p]),flush=True)
 report=dict(scope='fixed selected entries TP diagnostic; FAST/EARLY075 retrospectively use later strict admission and are not causal entry policies; measured-only; no independent test',source_sha256=sha(I),summary=out,results=results,order_authorized=False,test_used=False)
 p=O.with_suffix('.tmp');p.write_text(json.dumps(report,allow_nan=False));p.replace(O)
 print('DONE',flush=True)
if __name__=='__main__':main()
