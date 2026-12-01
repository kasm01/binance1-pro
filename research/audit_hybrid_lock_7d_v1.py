"""OHLC path scenarios, not tick replay. ROI percentage points, 3x."""
import json,statistics,math
from pathlib import Path
ROOT=Path('research/results')
TIERS=((.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2,.20),(2.50,.20))
def simulate(path,tiers,stop,horizon,order,leverage=3):
    peak=0.; trail=None
    for j,b in enumerate(path[:horizon]):
        o,h,l,c=(b[k]*leverage for k in ('o','h','l','c'))
        seq=(o,l,h,c) if order=='adverse_first' else (o,h,l,c)
        for k,x in enumerate(seq):
            level=max(v for v in (stop,trail) if v is not None) if stop is not None or trail is not None else None
            if level is not None and x<=level:
                return (x if k==0 else level),'LOCK' if trail is not None and (stop is None or trail>=stop) else 'STOP',j+1
            peak=max(peak,x)
            eligible=[gb for arm,gb in tiers if peak>=arm]
            if eligible:
                new=peak-eligible[-1]
                trail=new if trail is None else max(trail,new)
    return path[horizon-1]['c']*leverage,'TIME',horizon
def main():
    x=json.load(open(ROOT/'BINANCE1_MOVEMENT_7D_20261124.json'));events=x['events']
    profiles={'TIME_ONLY':(), 'HYBRID':TIERS,'LEGACY_4_024':((4,.24),),'HYBRID_COST_AWARE':tuple((a+.42,g) for a,g in TIERS)}
    report={}; per=[]
    for name,tiers in profiles.items():
      for stop in (None,-1.5,-3.0):
       for h in (3,5,10,15):
        for order in ('adverse_first','favorable_first'):
         trades=[simulate(e['path'],tiers,stop,h,order) for e in events]
         def stats(ix,cost):
          vals=[trades[i][0]-3*cost for i in ix]; gains=sum(v for v in vals if v>0);loss=-sum(v for v in vals if v<0)
          return {'n':len(vals),'net_roi':statistics.mean(vals) if vals else None,'win_rate':sum(v>0 for v in vals)/len(vals) if vals else None,'pf':gains/loss if loss else None,'lock':sum(trades[i][1]=='LOCK' for i in ix),'stop':sum(trades[i][1]=='STOP' for i in ix),'time':sum(trades[i][1]=='TIME' for i in ix),'mean_min':statistics.mean(trades[i][2] for i in ix) if ix else None}
         key=f'{name}|{stop}|{h}|{order}'
         report[key]={str(cost):stats(range(len(events)),cost) for cost in (.1,.14,.22)}
         if h==5 and stop==-3:
          report[key]['directions']={d:stats([i for i,e in enumerate(events) if e['direction']==d],.14) for d in ('LONG','SHORT')}
         if name=='HYBRID' and stop==-3 and h==5:per.append({'order':order,'trades':trades})
    out={'tiers':TIERS,'n':len(events),'leverage':3,'report':report,'example_event_results':per,'order_authorized':False,'assumptions':'Synthetic O-L-H-C / O-H-L-C paths in directional ROI; ideal stop fills within bar, adverse opening gaps at open; no latency, tick-size or funding. Not guaranteed bounds.'}
    (ROOT/'BINANCE1_HYBRID_LOCK_7D_20261124.json').write_text(json.dumps(out,indent=2))
    for name in profiles:
     for stop in (None,-1.5,-3.0):
      for h in (3,5,15):
       a=report[f'{name}|{stop}|{h}|adverse_first']['0.14'];b=report[f'{name}|{stop}|{h}|favorable_first']['0.14']
       print(name,stop,h,'net',round(a['net_roi'],4),round(b['net_roi'],4),'wins',round(a['win_rate'],3),round(b['win_rate'],3),'lock/stop/time',a['lock'],a['stop'],a['time'],'PF',round(a['pf'],3) if a['pf'] else None)
if __name__=='__main__':main()
