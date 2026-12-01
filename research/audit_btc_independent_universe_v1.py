"""Historical candidate ranking, no live universe changes.
Nonoverlapping 5m log returns, chronological split, BTC-flat excursions.
Liquidity snapshot is from Nov24, not historical executable liquidity."""
import json,gzip
from pathlib import Path
import numpy as np
R=Path('research/results');D=R/'public_1m_7d_20261124';MS=60000
def load(p):
 x=json.load(gzip.open(p,'rt'));raw=x['raw'];t=np.array([int(r[0])+MS for r in raw]);c=np.array([float(r[4]) for r in raw])
 assert np.all(np.diff(t)==MS) and np.all(c>0)
 return t,c,x['start']+135*MS,x['end']
t,btc,start,end=load(D/'BTCUSDT.json.gz')
idx=np.flatnonzero((t>=start)&(t<=end)&(t%(5*MS)==0))
mid=(start+end)//2
b=100*np.diff(np.log(btc[idx]));times=t[idx[1:]]
train=times<=mid;test=t[idx[:-1]]>=mid
liq=json.load(open(R/'BINANCE1_UNIVERSE_ROTATION_20261124.json'))
liqs={e['symbol']:e for e in liq['live']+liq['alternatives']}
def stats(y,beta,mask):
 x=b[mask];z=y[mask];res=z-beta*x;flat=np.abs(x)<=.10
 return dict(n=int(len(z)),corr=float(np.corrcoef(x,z)[0,1]),resid_rms=float(np.sqrt(np.mean(res**2))),flat_n=int(flat.sum()),flat_move_pct=float(100*np.mean(np.abs(z[flat])>=.5)),flat_long=int(np.sum(z[flat]>=.5)),flat_short=int(np.sum(z[flat]<=-.5)),move_pct=float(100*np.mean(np.abs(z)>=.5)),strong_pct=float(100*np.mean(np.abs(z)>=1)))
out=[]
for p in sorted(D.glob('*.json.gz')):
 sym=p.name.split('.')[0]
 if sym in ('BTCUSDT','ETHUSDT'):continue
 tt,c,ss,ee=load(p);assert np.array_equal(tt,t) and ss==start and ee==end
 y=100*np.diff(np.log(c[idx]));beta=float(np.cov(b[train],y[train],ddof=0)[0,1]/np.var(b[train]))
 a=stats(y,beta,train);v=stats(y,beta,test);l=liqs.get(sym,{})
 out.append(dict(symbol=sym,beta=beta,train=a,test=v,spread_bps=l.get('spread_bps'),depth=l.get('top_quote_min_usdt'),quote_volume=l.get('quote_volume')))
# rank on first half only, equal-weight percentile of independent frequency and low absolute correlation;
# second half descriptive, no retrospective selection.
for row in out:
 a=row['train'];row['score']=.6*np.mean([e['train']['flat_move_pct']<=a['flat_move_pct'] for e in out])+.4*np.mean([abs(e['train']['corr'])>=abs(a['corr']) for e in out])
out.sort(key=lambda e:-e['score'])
for e in out:
 a=e['train'];v=e['test'];print(e['symbol'],round(e['score'],3),round(a['corr'],3),round(v['corr'],3),round(a['flat_move_pct'],2),round(v['flat_move_pct'],2),v['flat_long'],v['flat_short'],None if e['spread_bps'] is None else round(e['spread_bps'],2),None if e['depth'] is None else round(e['depth']))
(R/'BINANCE1_BTC_INDEPENDENT_UNIVERSE_20261125.json').write_text(json.dumps(dict(start=start,end=end,mid=mid,rows=out,notes='historical 40 symbols only; rank first half, validate descriptive second half; liquidity snapshot Nov24; no live selection'),indent=2))
