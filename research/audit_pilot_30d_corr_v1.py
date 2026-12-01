import gzip,json,numpy as np
from pathlib import Path
R=Path('research/results');D=R/'pilot_public_1m_30d_20261125';syms=[];rets=[]
for p in sorted(D.glob('*.json.gz')):
 s=p.name.split('.')[0]
 if s in ('BTCUSDT','ETHUSDT'):continue
 a=json.load(gzip.open(p,'rt'))['raw'];t=np.array([int(x[0]) for x in a]);c=np.array([float(x[4]) for x in a])
 if not syms:ref=t
 assert np.array_equal(t,ref)
 syms.append(s);rets.append(np.diff(np.log(c[135:])))
r=np.array(rets);rows=[]
for interval in (1,5,15):
 x=r[:,:r.shape[1]//interval*interval].reshape(len(syms),-1,interval).sum(2);corr=np.corrcoef(x)
 pairs=sorted([(float(corr[i,j]),syms[i],syms[j]) for i in range(len(syms)) for j in range(i)],reverse=True)
 rows.append(dict(interval=interval,mean=float(np.mean([v[0] for v in pairs])),pairs=pairs,matrix=corr.tolist()))
 print(interval,'mean',rows[-1]['mean'],'top',pairs[:8])
(R/'BINANCE1_PILOT_30D_CORR_20261125.json').write_text(json.dumps(dict(symbols=syms,rows=rows,notes='Full-period descriptive correlation only; not causal admission gate; nonoverlapping log returns.'),indent=2))
