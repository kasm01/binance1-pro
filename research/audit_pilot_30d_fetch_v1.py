"""Resumable public 1m history, bounded sequential requests; no orders."""
import json,gzip,time,requests,os,shutil
from pathlib import Path
from scanner.pilot_signal_only_v1 import PILOT
MS=60000
R=Path('research/results');D=R/'pilot_public_1m_30d_20261125';D.mkdir(exist_ok=True)
old=R/'public_1m_7d_20261124'
ref=json.load(gzip.open(old/'BTCUSDT.json.gz','rt'));end=ref['end'];start=end-30*1440*MS-135*MS
session=requests.Session();calls=0
for sym in (*PILOT,'BTCUSDT','ETHUSDT'):
    dest=D/(sym+'.json.gz')
    if dest.exists():continue
    if shutil.disk_usage(D).free<2*1024**3:raise SystemExit('disk floor')
    # Reuse validated aligned 7-day suffix.
    cached=json.load(gzip.open(old/(sym+'.json.gz'),'rt'))
    assert cached['end']==end and cached['start']>=start
    tail=cached['raw'];prefix=[];a=start
    while a<cached['start']:
        b=min(a+1499*MS,cached['start'])
        r=session.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=a,endTime=b-1,limit=1499),timeout=15);calls+=1
        if r.status_code in (418,429):raise SystemExit('rate limit')
        r.raise_for_status()
        if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=900:raise SystemExit('weight safety stop')
        x=r.json();assert len(x)==(b-a)//MS and all(int(v[0])==a+i*MS for i,v in enumerate(x)),(sym,a,len(x))
        prefix.extend(x);a=b;time.sleep(.45)
    rows=prefix+tail
    assert len(rows)==(end-start)//MS and all(int(v[0])==start+i*MS and int(v[6])==start+(i+1)*MS-1 for i,v in enumerate(rows))
    tmp=dest.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as f:json.dump(dict(start=start,end=end,raw=rows),f)
    os.replace(tmp,dest);print('COMPLETE',sym,len(rows),'calls',calls,flush=True)
print('DONE',calls,flush=True)
