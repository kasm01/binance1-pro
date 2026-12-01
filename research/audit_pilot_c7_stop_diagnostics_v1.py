"""Stop diagnostic on previously inspected historical paper replay; no orders."""
import json,gzip,statistics as st
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
R=Path('research/results')
data=json.loads((R/'BINANCE1_PILOT_C7_DURATION_V1.json').read_text())
bars={}
for f in (R/'pilot_public_1m_30d_20261125').glob('*.json.gz'):
 raw=json.load(gzip.open(f,'rt'))['raw']
 bars[f.name.split('.')[0]]={int(r[0]):r for r in raw}
def enrich(t):
 start=int(t['id'].split(':')[0]);n=int(t['duration']);b=bars[t['symbol']]
 rows=[b[start+60000*j] for j in range(n)]
 entry=float(rows[0][1]);exit=float(b[start+n*60000][1]);sg=1 if t['direction']=='LONG' else -1
 roi=lambda p:sg*200*(float(p)/entry-1)
 close=[roi(r[4]) for r in rows]
 high=[roi(r[2 if sg==1 else 3]) for r in rows]
 low=[roi(r[3 if sg==1 else 2]) for r in rows]
 trigger=close[-1];gross=roi(exit)
 assert abs(gross-.28-t['roi'])<1e-8
 assert trigger<=-2+1e-8 and all(v>-2 for v in close[:-1])
 assert abs(max([0]+close)-t['peak_roi'])<1e-8
 return dict(t,entry_time=datetime.fromtimestamp(start/1000,timezone(timedelta(hours=3))).isoformat(),entry=entry,exit=exit,trigger_roi=trigger,gross_exit=gross,trigger_overshoot=-2-trigger,fill_drift=gross-trigger,ohlc_mfe=max([0]+high),ohlc_mae=min([0]+low),first_close=close[0],second_close=close[1] if n>=2 else None,close_path=close,first_ohlc_stop=next((i+1 for i,x in enumerate(low) if x<=-2),None))
def summary(a):
 return dict(n=len(a),pnl=sum(t['pnl'] for t in a),mean_roi=st.mean(t['roi'] for t in a),avg_trigger=st.mean(t['trigger_roi'] for t in a),avg_gross_exit=st.mean(t['gross_exit'] for t in a),avg_overshoot=st.mean(t['trigger_overshoot'] for t in a),avg_fill_drift=st.mean(t['fill_drift'] for t in a),worst=min(t['roi'] for t in a),median=st.median(t['roi'] for t in a),peak_close_positive=sum(t['peak_roi']>0 for t in a),peak_close_net_positive=sum(t['peak_roi']>.28 for t in a),ohlc_net_positive=sum(t['ohlc_mfe']>.28 for t in a),ohlc_positive=sum(t['ohlc_mfe']>0 for t in a),ohlc_first_min_stop=sum(t['first_ohlc_stop']==1 for t in a),ohlc_stop_before_trigger=sum(t['first_ohlc_stop']<t['duration'] for t in a),first_close_negative=sum(t['first_close']<0 for t in a),first_close_below_cost=sum(t['first_close']<=.28 for t in a),duration=dict(Counter(t['duration'] for t in a)),roi_bands=dict(Counter('2.28..3' if t['roi']>=-3 else '3..4' if t['roi']>=-4 else '4..5' if t['roi']>=-5 else '5+' for t in a)),directions=dict(Counter(t['direction'] for t in a)),regimes=dict(Counter(t['regime'] for t in a)))
res={}
for mode in ('BASE','STALL2'):
 a=[enrich(t) for t in data['trades'][mode] if t['reason']=='STOP']
 s=summary(a);groups=defaultdict(list)
 for t in a:groups[t['symbol']].append(t)
 s['coins']={k:dict(n=len(v),pnl=sum(t['pnl'] for t in v),roi=st.mean(t['roi'] for t in v),worst=min(t['roi'] for t in v)) for k,v in groups.items()}
 res[mode]=dict(summary=s,trades=a)
 print(mode,json.dumps(s),flush=True)
 print('WORST',mode,json.dumps(sorted(a,key=lambda t:t['roi'])[:6]),flush=True)
base={t['id']:t for t in res['BASE']['trades']};stall={t['id']:t for t in res['STALL2']['trades']}
new_all={t['id']:t for t in data['trades']['STALL2']}
avoided=[new_all[k] for k in base.keys()-stall.keys() if k in new_all]
paired=dict(common=len(base.keys()&stall.keys()),base_stop_not_opened=len(base.keys()-new_all.keys()),new_stop=len(stall.keys()-base.keys()),base_stop_other_exit=len(avoided),other_reasons=dict(Counter(t['reason'] for t in avoided)),old_pnl=sum(base[t['id']]['pnl'] for t in avoided),new_pnl=sum(t['pnl'] for t in avoided),old_roi=sum(base[t['id']]['roi'] for t in avoided),new_roi=sum(t['roi'] for t in avoided))
print('PAIRED',json.dumps(paired),flush=True)
(R/'BINANCE1_PILOT_STOP_DIAGNOSTICS_V1.json').write_text(json.dumps(dict(profiles=res,paired=paired,notes='OHLC extrema are bounds, not ordered tick path; close-trigger next-open fills. No real orders.'),indent=2))
