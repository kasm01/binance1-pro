"""Research-only trade pressure and depth-walk estimates. No order authority."""
from math import isfinite
def trade_pressure(rows,cut_ms,direction,coverage_verified=False,window_ms=1000):
 out=dict(state='UNVERIFIED',order_authorized=False)
 if not coverage_verified or direction not in ('LONG','SHORT') or window_ms<=0:return out
 # rows: id, timestamp, price, quantity, buyer_is_maker
 a=[r for r in rows if cut_ms-window_ms<=r[1]<cut_ms]
 if len(a)<2:return out
 if any(not all(isfinite(v) and v>0 for v in r[2:4]) or type(r[4]) is not bool for r in a):return out
 if any(y[0]!=x[0]+1 or y[1]<x[1] for x,y in zip(a,a[1:])):return out
 sg=1 if direction=='LONG' else -1
 total=sum(r[2]*r[3] for r in a)
 flow=sg*sum(r[2]*r[3]*(-1 if r[4] else 1) for r in a)/total
 return dict(state='MEASURED_PROXY',order_authorized=False,prints=len(a),notional=total,directional_flow=flow,directional_return_pct=sg*100*(a[-1][2]/a[0][2]-1),max_jump_pct=max(abs(100*(y[2]/x[2]-1)) for x,y in zip(a,a[1:])),last_age_ms=cut_ms-a[-1][1],spread=None,depth=None)
def depth_guard(bids,asks,*,direction,quantity,now_ms,book_ms,sequence_verified=False,max_age_ms=500,max_spread_pct=.10,max_roundtrip_impact_pct=.15):
 out=dict(state='REJECT',order_authorized=False)
 def fail(reason):return dict(out,reason=reason)
 if not sequence_verified:return fail('BOOK_UNVERIFIED')
 if direction not in ('LONG','SHORT') or not isfinite(quantity) or quantity<=0:return fail('INVALID_REQUEST')
 if not all(isfinite(v) for v in (now_ms,book_ms,max_age_ms,max_spread_pct,max_roundtrip_impact_pct)) or not 0<=now_ms-book_ms<=max_age_ms or min(max_spread_pct,max_roundtrip_impact_pct)<0:return fail('STALE_OR_INVALID')
 if not bids or not asks:return fail('EMPTY_BOOK')
 if any(not all(isfinite(v) and v>0 for v in r) for r in (*bids,*asks)):return fail('INVALID_LEVEL')
 if any(y[0]>=x[0] for x,y in zip(bids,bids[1:])) or any(y[0]<=x[0] for x,y in zip(asks,asks[1:])) or bids[0][0]>=asks[0][0]:return fail('CROSSED_OR_UNSORTED')
 mid=(bids[0][0]+asks[0][0])/2;spread=100*(asks[0][0]-bids[0][0])/mid
 def walk(levels):
  remaining=quantity;value=0.
  for p,q in levels:
   n=min(q,remaining);value+=p*n;remaining-=n
   if remaining<=quantity*1e-12:return value/quantity
  return None
 buy,sell=walk(asks),walk(bids)
 if buy is None or sell is None:return fail('DEPTH_INSUFFICIENT')
 impact=100*(buy-sell)/mid
 reason='SPREAD_HIGH' if spread>max_spread_pct else 'IMPACT_HIGH' if impact>max_roundtrip_impact_pct else 'DEPTH_PROXY_PASS'
 return dict(state='SHADOW_PASS' if reason=='DEPTH_PROXY_PASS' else 'REJECT',reason=reason,order_authorized=False,spread_pct=spread,roundtrip_impact_pct=impact,entry_vwap=buy if direction=='LONG' else sell,exit_vwap=sell if direction=='LONG' else buy,book_age_ms=now_ms-book_ms)
