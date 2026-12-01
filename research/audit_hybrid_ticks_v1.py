"""Small stratified historical trade-print replay; not executable quotes."""
import json,gzip,time,requests,random,statistics,datetime,zipfile,io,csv
from pathlib import Path
from collections import defaultdict
ROOT=Path('research/results')
TIERS=((.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2,.20),(2.50,.20))
def main():
 x=json.load(open(ROOT/'BINANCE1_MOVEMENT_7D_20261124.json'))
 groups=defaultdict(list)
 for e in x['events']:groups[((e['t']-x['start']-1)//86400000,e['direction'])].append(e)
 rng=random.Random(20261124); sample=[rng.choice(g) for k,g in sorted(groups.items())]
 folder=ROOT/'aggtrades_lock_sample_20261124';folder.mkdir(exist_ok=True)
 results=[];errors=[];calls=0;blocked=False;s=requests.Session()
 for e in sample:
  sym=e['symbol']; t=e['t']; end=t+300000; p=folder/f'{sym}_{t}.json.gz'
  try:
   if p.exists():raw=json.load(gzip.open(p,'rt'))
   else:
    if blocked:raise ValueError('rate limit deferred')
    raw=[]
    for day in sorted({datetime.datetime.fromtimestamp(z/1000,datetime.timezone.utc).date().isoformat() for z in (t,end-1)}):
     url=f'https://data.binance.vision/data/futures/um/daily/aggTrades/{sym}/{sym}-aggTrades-{day}.zip'
     calls+=1
     with s.get(url,timeout=30,stream=True) as r:
      r.raise_for_status()
      buf=io.BytesIO()
      for chunk in r.iter_content(65536):
       buf.write(chunk)
       if buf.tell()>60_000_000:raise ValueError('archive budget exceeded')
     with zipfile.ZipFile(buf) as z:
      with z.open(z.namelist()[0]) as f:
       for row in csv.reader(io.TextIOWrapper(f)):
        if not row[0].isdigit():continue
        ts=int(row[5])
        if t<=ts<end:raw.append({'a':int(row[0]),'p':row[1],'T':ts})
    raw.sort(key=lambda a:a['a'])
    with gzip.open(p,'wt') as f:json.dump(raw,f)
   if len(raw)<2:raise ValueError('insufficient prints')
   if any(b['a']!=a['a']+1 or b['T']<a['T'] for a,b in zip(raw,raw[1:])):raise ValueError('noncontiguous')
   sign=1 if e['direction']=='LONG' else -1
   scenarios={}
   for latency in (0,250,1000):
    entry=next((a for a in raw if a['T']>=t+latency),None)
    if entry is None:continue
    px=float(entry['p']); peak=0;trail=None;trigger=None;reason='TIME';ret=0
    for a in raw:
     if a['a']<=entry['a']:continue
     v=sign*300*(float(a['p'])/px-1);ret=v
     if trigger is not None:
      if a['T']>=trigger+latency:break
      continue
     level=max(-3,trail if trail is not None else -3)
     if v<=level:
      trigger=a['T'];reason='LOCK' if trail is not None else 'STOP'
      if latency==0:break
      continue
     peak=max(peak,v)
     gs=[g for arm,g in TIERS if peak>=arm]
     if gs:trail=max(trail if trail is not None else -3,peak-gs[-1])
    if trigger is not None and a['T']<trigger+latency:continue
    scenarios[str(latency)]={'gross_roi':ret,'net_roi':ret-.42,'reason':reason,'peak_roi':peak,'entry_delay_ms':entry['T']-t,'exit_delay_ms':a['T']-t,'fill_proxy':True}
   results.append({'symbol':sym,'t':t,'direction':e['direction'],'prints':len(raw),'scenarios':scenarios})
   print('OK',sym,len(raw),scenarios,flush=True)
  except Exception as exc:errors.append({'symbol':sym,'t':t,'error':str(exc)});print('ERROR',sym,str(exc),flush=True)
  if blocked:break
  time.sleep(.5)
 summary={}
 for k in ('0','250','1000'):
  v=[a['scenarios'][k]['net_roi'] for a in results if k in a['scenarios']]
  summary[k]={'n':len(v),'mean_net_roi':statistics.mean(v) if v else None,'wins':sum(z>0 for z in v)}
 out={'requested':len(sample),'sample':[(e['symbol'],e['t'],e['direction']) for e in sample],'calls':calls,'errors':errors,'results':results,'summary':summary,'order_authorized':False}
 (ROOT/'BINANCE1_HYBRID_TICK_SAMPLE_20261124.json').write_text(json.dumps(out,indent=2))
 print('SUMMARY',summary,'CALLS',calls,'ERRORS',errors,flush=True)
if __name__=='__main__':main()
