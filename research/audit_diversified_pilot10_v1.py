"""Fixed historical split, descriptive diversification, no live changes."""
import json,gzip
from pathlib import Path
import numpy as np
R=Path('research/results');D=R/'public_1m_7d_20261124';MS=60000
base=json.load(gzip.open(D/'BTCUSDT.json.gz','rt'));t=np.array([int(r[0])+MS for r in base['raw']]);start=base['start']+135*MS;end=base['end'];mid=(start+end)//2
syms=[];cl=[]
for p in sorted(D.glob('*.json.gz')):
 s=p.name.split('.')[0]
 if s in ('BTCUSDT','ETHUSDT'):continue
 x=json.load(gzip.open(p,'rt'));assert x['start']==base['start'] and x['end']==end
 assert np.array_equal(t,np.array([int(r[0])+MS for r in x['raw']]))
 c=np.array([float(r[4]) for r in x['raw']]);assert np.all(c>0)
 syms.append(s);cl.append(c)
C=np.log(np.array(cl));ret={};corr={}
for h in (1,3,5,15):
 ix=np.flatnonzero((t>=start)&(t<=end)&(t%(h*MS)==0));r=100*np.diff(C[:,ix],axis=1)
 masks=[t[ix[1:]]<=mid,t[ix[:-1]]>=mid]
 ret[h]=[r[:,m] for m in masks]
 corr[h]=[np.corrcoef(v) for v in ret[h]]
liq={e['symbol']:e for e in json.load(open(R/'BINANCE1_UNIVERSE_SHORTLIST_V2_20261125.json'))['rows']}
depth={e['symbol']:e for e in json.load(open(R/'BINANCE1_SHORTLIST_DEPTH_20261125.json'))['rows']}
# liquidity snapshot later than historical split: current feasibility screen, not backtest
eligible=[];rows=[]
for i,s in enumerate(syms):
 l=liq.get(s,{});d=depth.get(s,{})
 spread=d.get('spread_bps',l.get('spread'));dep=d.get('depth10')
 if spread is None:continue
 # provisional cost <= 6 bps, volume >=5m, measured near depth >=500 or top >=500
 feasible=spread<=6 and l.get('volume',0)>=5e6 and (dep is not None and dep>=500 or l.get('depth',0)>=500)
 a=ret[5][0][i];b=ret[5][1][i]
 row=dict(symbol=s,i=i,spread=spread,depth10=dep,top=l.get('depth'),feasible=feasible,move_train=float(np.mean(abs(a)>=.5)),move_test=float(np.mean(abs(b)>=.5)),strong_train=float(np.mean(abs(a)>=1)),strong_test=float(np.mean(abs(b)>=1)))
 rows.append(row)
 if feasible:eligible.append(row)
# movement percentile, cost percentile, measured depth proxy percentile;
# greedy penalty for positive pairwise correlation, first half only.
for x in eligible:
 x['base']=.55*np.mean([y['move_train']<=x['move_train'] for y in eligible])+.25*np.mean([y['spread']>=x['spread'] for y in eligible])+.20*np.mean([(y['depth10'] or y['top'] or 0)<=(x['depth10'] or x['top'] or 0) for y in eligible])
selected=[]
while len(selected)<min(10,len(eligible)):
 def score(x):
  c=[max(0,float(corr[h][0][x['i'],y['i']])) for y in selected for h in (1,3,5,15)]
  return x['base']-.45*(np.mean(c) if c else 0)-.15*(max(c) if c else 0)
 a=max((x for x in eligible if x not in selected),key=score);a['selection_score']=float(score(a));selected.append(a)
def metrics(names):
 ids=[syms.index(s) for s in names];out={}
 for h in (1,3,5,15):
  out[str(h)]=[]
  for j in (0,1):
   r=ret[h][j][ids];c=corr[h][j][np.ix_(ids,ids)];pairs=c[np.triu_indices(len(ids),1)]
   out[str(h)].append(dict(mean_corr=float(pairs.mean()),max_corr=float(pairs.max()),pairs_gt_07=int(sum(pairs>.7)),same_sign_80_pct=float(100*np.mean(np.maximum((r>0).sum(axis=0),(r<0).sum(axis=0))>=.8*len(ids))),strong_same_3_pct=float(100*np.mean(np.maximum((r>=.5).sum(axis=0),(r<=-.5).sum(axis=0))>=3))))
 return out
old=['PIEVERSEUSDT','ARIAUSDT','ELSAUSDT','PROMUSDT','VVVUSDT','INJUSDT','PHAROSUSDT','AKEUSDT','QNTUSDT','TRXUSDT']
names=[e['symbol'] for e in selected]
result=dict(start=start,end=end,eligible=len(eligible),selected=selected,old=metrics(old),new=metrics(names),rows=rows,order_authorized=False,notes='Selection uses first-half movement/correlation and later liquidity snapshot; not prospective. Depth proxies mixed. No profitability claim.')
(R/'BINANCE1_DIVERSIFIED_PILOT10_20261125.json').write_text(json.dumps(result,indent=2))
print('ELIGIBLE',len(eligible))
for e in selected:print(e['symbol'],round(e['move_train']*100,2),round(e['move_test']*100,2),round(e['spread'],2),e['depth10'],round(e['selection_score'],3))
print('OLD',result['old']);print('NEW',result['new'])
for j in (0,1):
 ids=[syms.index(s) for s in names];c=corr[5][j][np.ix_(ids,ids)]
 print('PAIRS',j,sorted([(round(float(c[a,b]),3),names[a],names[b]) for a in range(len(ids)) for b in range(a+1,len(ids))],reverse=True)[:5])
