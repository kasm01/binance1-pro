"""Causal trade-print geometry, extracted legacy confirmation weights.
Research only. No exchange clients, account access, routing or orders.
Caller must certify full contiguous trade stream coverage.
"""
import math
def inspect(trades,minute_ms,seconds,direction,*,coverage_verified=False):
    out={'state':'UNVERIFIED','order_authorized':False,'telegram_ready':False,'direction':direction}
    if not coverage_verified or direction not in ('LONG','SHORT') or seconds not in (5,10,15,20,30,36):return out
    end=minute_ms+seconds*1000
    rows=[r for r in trades if minute_ms<=r[0]<end]
    if len(rows)<2 or any(not math.isfinite(p) or not math.isfinite(q) or p<=0 or q<=0 or type(m) is not bool for t,p,q,m in rows):return out
    if any(b[0]<a[0] for a,b in zip(rows,rows[1:])):return out
    op=rows[0][1];px=rows[-1][1];hi=max(r[1] for r in rows);lo=min(r[1] for r in rows)
    if hi<=lo:return out
    sg=1 if direction=='LONG' else -1
    total=sum(p*q for t,p,q,m in rows);flow=sg*sum(p*q*(-1 if m else 1) for t,p,q,m in rows)/total
    body=abs(px-op)/(hi-lo);span=hi-op if sg==1 else op-lo
    retrace=min(1,(hi-px if sg==1 else px-lo)/span) if span>0 else 1
    location=(px-lo if sg==1 else hi-px)/(hi-lo)
    support=sg*(px-op)>0
    quality=.30*support+.25*min(1,body/.15)+.25*(1-retrace)+.20*location
    ret=sg*100*(px/op-1)
    # Fixed exploratory thresholds, not legacy calibrated trading authority.
    state='MICRO_CANDIDATE' if support and ret>=.10 and flow>=.20 and body>=.15 and retrace<=.50 and quality>=.52 else 'NO_CANDIDATE'
    return dict(out,state=state,ret_pct=ret,flow=flow,quality=quality,retrace=retrace,body=body,price=px,count=len(rows),close_ms=end)
