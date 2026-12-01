"""Retrospective measured-print portfolio simulation, not live execution.
No orders, no sealed test. Missing payoff coverage excluded and explicitly counted.
"""
import collections, gzip, hashlib, heapq, json, math, statistics
from pathlib import Path
R=Path('research/results/micro_sniper_early_v3')
A=Path('research/results/scalp_archive_dataset_v2')
F=Path('research/results/scalp_net_roi_dataset_v1')
O=Path('research/results/BINANCE1_FINAL_SCALP_PORTFOLIO_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def simulate(rows,extra=0):
 cash=2000.;peak=cash;dd=0.;active={};exits=[];counts=collections.Counter();reasons=collections.Counter();trades=[];max_open=0;daily=collections.defaultdict(collections.Counter)
 # Admission on observed time, reserve symbol and margin before simulated entry.
 # No ranking on future outcome. Stable symbol/direction tie-break.
 def close_until(t):
  nonlocal cash,peak,dd
  while exits and exits[0][0]<=t:
   _,s=heapq.heappop(exits);e=active.pop(s)
   pnl=e['margin']*(e['roi']-extra)/100
   cash+=pnl;peak=max(peak,cash);dd=max(dd,100*(peak-cash)/peak)
   e.update(net_roi=e['roi']-extra,pnl=pnl,balance=cash)
   trades.append(e);reasons[e['reason']]+=1
   daily[e['day']]['wins' if pnl>0 else 'losses' if pnl<0 else 'flat']+=1
   daily[e['day']]['pnl']+=pnl
 for e in sorted(rows,key=lambda x:(x['observed_ms'],x['symbol'],x['direction'])):
  counts['candidates']+=1;close_until(e['observed_ms'])
  v=e['payoff'];s=e['symbol'];d=e['direction']
  if v['state']!='MEASURED':
   counts['unavailable']+=1;continue
  counts['measured']+=1
  if s in active:counts['symbol_busy']+=1;continue
  if sum(x['direction']==d for x in active.values())>=4:counts['side_full']+=1;continue
  if len(active)>=8:counts['total_full']+=1;continue
  # Eight equal slots; fixed initial maximum 250, reduced as realized equity falls.
  margin=min(250.,cash/8,max(0.,cash-sum(x['margin'] for x in active.values())))
  if margin<=0:counts['capital_reject']+=1;continue
  assert e['observed_ms']+250<=v['entry_ms']<=v['trigger_ms']<v['exit_ms']
  assert math.isfinite(v['roi']) and abs(v['roi']-v['gross_roi']+.28)<1e-9
  active[s]=dict(symbol=s,direction=d,day=e['day'],observed_ms=e['observed_ms'],entry_ms=v['entry_ms'],exit_ms=v['exit_ms'],margin=margin,roi=v['roi'],reason=v['reason'],mfe=v.get('mfe'),mae=v.get('mae'))
  heapq.heappush(exits,(v['exit_ms'],s));counts['opened']+=1;max_open=max(max_open,len(active))
 close_until(float('inf'));assert not active and len(trades)==counts['opened']
 win=[x['pnl'] for x in trades if x['pnl']>0];loss=[x['pnl'] for x in trades if x['pnl']<0]
 assert counts['candidates']==sum(counts[k] for k in ('unavailable','symbol_busy','side_full','total_full','capital_reject','opened'))
 assert abs(cash-2000-sum(win)-sum(loss))<1e-7
 return dict(counts=dict(counts),wins=len(win),losses=len(loss),flat=len(trades)-len(win)-len(loss),gross_profit=sum(win),gross_loss=sum(loss),net=cash-2000,final=cash,return_pct=(cash/2000-1)*100,pf=sum(win)/-sum(loss) if loss else None,realized_dd_pct=dd,max_open=max_open,worst_trade=min([x['pnl'] for x in trades],default=0),mean_roi=statistics.mean([x['net_roi'] for x in trades]) if trades else None,reasons=dict(reasons),by_direction={d:dict(n=sum(x['direction']==d for x in trades),wins=sum(x['direction']==d and x['pnl']>0 for x in trades),losses=sum(x['direction']==d and x['pnl']<0 for x in trades),pnl=sum(x['pnl'] for x in trades if x['direction']==d)) for d in ('LONG','SHORT')},daily={k:dict(v) for k,v in sorted(daily.items())},trades=trades)
def main():
 m=json.loads((R/'summary_v3.json').read_text());assert m['complete'] and not m['test_used'] and not m['order_authorized']
 profiles=collections.defaultdict(list);day=m['day']
 for c in m['coins']:
  s=c['symbol'];p=R/f'{s}-{day}.json';assert sha(p)==c['sha256']
  a=json.loads(p.read_text());assert not a['order_authorized'] and not a['test_used']
  for e in a['results']:
   for k,v in e['profiles'].items():profiles[k].append(dict(symbol=s,day=day,direction=e['direction'],observed_ms=v['observed_ms'],payoff=v['payoff']))
 for k,v in profiles.items():assert len(v)==m['aggregate'][k]['candidates']
 a=json.loads((A/'full_batch_status_v2.json').read_text());b=json.loads((F/'batch_status.json').read_text())
 assert a['completed']==a['expected']==310 and b['completed']==b['expected']==250
 assert all(x['rc']==0 for x in a['results']+b['results'])
 src={(x['symbol'],x['day']):x for x in a['results']}
 wide=[]
 for c in b['results']:
  s,d=c['symbol'],c['day']
  import datetime as dt
  t=int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if t+86400000<=a['start']+18*86400000 or t>=a['start']+24*86400000:continue
  name=f'{s}-{d}.jsonl.gz';p=F/name;z=A/name
  assert sha(p)==c['payoff_sha256'] and sha(z)==src[s,d]['dataset_sha256']
  refs={}
  with gzip.open(z,'rt') as f:
   for e in map(json.loads,f):
    if e['split']=='calibration':refs[e['minute'],e['direction']]=e['observed_ms']
  with gzip.open(p,'rt') as f:
   for e in map(json.loads,f):
    if e['split']!='calibration':continue
    assert refs.pop((e['minute'],e['direction']))==e['observed_ms']
    wide.append(dict(symbol=s,day=d,direction=e['direction'],observed_ms=e['observed_ms'],payoff=e['outcomes']['P2']))
  assert not refs
 assert len(wide)==29793
 profiles['BASE_CAL_6D']=wide
 out={}
 for k,rows in profiles.items():
  out[k]={}
  for mode,extra in [('normal',0),('stress',.16)]:
   r=simulate(rows,extra);out[k][mode]=r
   print(k,mode,json.dumps({x:y for x,y in r.items() if x not in ('trades','daily')}),flush=True)
 report=dict(scope='development calibration retrospective measured-only counterfactual; not full causal replay; no EV/AMMG admission applied; actual EV gate rejects all 14834 audited late-calibration candidates',assumptions=dict(initial=2000,leverage=2,slots=8,max_side=4,margin_max=250,margin_rule='min(250, realized equity/8, available realized cash)',cost_roi=.28,extra_stress_roi=.16,stop_gross_roi=.75,horizon_s=300,drawdown='realized only; no intratrade mark-to-market',missing='excluded retrospectively before admission, may bias results',tie='observed_ms,symbol,direction',correlation='not applied; same-symbol exclusion only'),profiles=out,test_used=False,order_authorized=False)
 p=O.with_suffix('.tmp');p.write_text(json.dumps(report,indent=2,allow_nan=False));p.replace(O);print('DONE',O,flush=True)
if __name__=='__main__':main()
