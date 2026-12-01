"""Causal peer breadth and symmetric legacy 20/30s hazard evidence.
No routing, no permission to trade. Thresholds exploratory."""
from statistics import median
from math import isfinite

def market_context(histories,symbol,direction,minute_ms,universe):
    out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
    if direction not in ('LONG','SHORT') or symbol not in universe:return out
    values={}
    for s in universe:
        b=histories.get(s,[])[-6:]
        if len(b)!=6 or any(x['t']!=minute_ms-(6-i)*60000 for i,x in enumerate(b)):continue
        p=[float(x['c']) for x in b]
        if not all(isfinite(x) and x>0 for x in p):continue
        values[s]=100*(p[-1]/p[0]-1)
    peers=[v for s,v in values.items() if s!=symbol]
    if symbol not in values or len(peers)<8:return out
    sg=1 if direction=='LONG' else -1
    aligned=sum(sg*v>=.15 for v in peers);opposed=sum(sg*v<=-.15 for v in peers)
    rel=sg*(values[symbol]-median(peers))
    state='COMMON_ALIGNED' if aligned>=5 else 'COMMON_OPPOSED' if opposed>=5 else 'MIXED'
    return dict(out,state=state,peer_count=len(peers),aligned=aligned,opposed=opposed,relative_pct=rel,peer_median_pct=median(peers),close_ms=minute_ms)

def micro_breadth(buffers,symbol,direction,minute_ms,seconds,observed_ms):
    out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
    if direction not in ('LONG','SHORT') or seconds not in (5,10,15,20,30,36):return out
    cut=minute_ms+seconds*1000
    if observed_ms<cut:return out
    values={}
    for s,b in buffers.items():
        if not b.covered(minute_ms,cut):continue
        rows=[r for r in b.rows if minute_ms<=r[0]<cut]
        if len(rows)<2:continue
        values[s]=100*(rows[-1][1]/rows[0][1]-1)
    peers=[v for s,v in values.items() if s!=symbol]
    if symbol not in values or len(peers)<7:return dict(out,peer_count=len(peers))
    sg=1 if direction=='LONG' else -1
    aligned=sum(sg*v>=.10 for v in peers);opposed=sum(sg*v<=-.10 for v in peers)
    return dict(out,state='COMMON_ALIGNED' if aligned>=5 else 'COMMON_OPPOSED' if opposed>=5 else 'MIXED',peer_count=len(peers),aligned=aligned,opposed=opposed,relative_pct=sg*(values[symbol]-median(peers)),cutoff_ms=cut)

def snapshot(rows,minute_ms,seconds,direction,coverage):
    if not coverage or direction not in ('LONG','SHORT'):return None
    a=[r for r in rows if minute_ms<=r[0]<minute_ms+seconds*1000]
    if len(a)<2:return None
    if any(not isfinite(p) or not isfinite(q) or p<=0 or q<=0 or type(m) is not bool for t,p,q,m in a):return None
    if any(y[0]<x[0] for x,y in zip(a,a[1:])):return None
    sg=1 if direction=='LONG' else -1
    flow=sg*sum(p*q*(-1 if m else 1) for t,p,q,m in a)/sum(p*q for t,p,q,m in a)
    ret=sg*100*(a[-1][1]/a[0][1]-1)
    return dict(flow=flow,ret_pct=ret,price=a[-1][1],count=len(a))

def hazard20(s5,s20,previous_opposing):
    out=dict(state='INSUFFICIENT',order_authorized=False,telegram_ready=False)
    if not s5 or not s20:return out
    confirmed=previous_opposing and s20['ret_pct']>=.01
    delta=s20['flow']-s5['flow']
    state='NOT_APPLICABLE' if not confirmed else 'PENDING' if s20['flow']>=.60 and delta>=.30 else 'NORMAL'
    return dict(out,state=state,flow_delta=delta,ret20=s20['ret_pct'])

def hazard30(d20,s20,s30):
    out=dict(state='INSUFFICIENT',order_authorized=False,telegram_ready=False)
    if not s20 or not s30 or d20.get('state')=='INSUFFICIENT':return out
    delta=s30['ret_pct']-s20['ret_pct']
    state=d20['state']
    if state=='PENDING':state='CONTINUED_SHADOW' if delta>0 else 'REBOUND_CAUTION'
    return dict(out,state=state,ret_delta_pct=delta,flow30=s30['flow'])

def absorption(s20,s30,book20=None,book30=None):
    out=dict(state='INSUFFICIENT',order_authorized=False,telegram_ready=False)
    if not s20 or not s30:return out
    # cumulative flow alone cannot identify absorption: label only a proxy.
    delta=s30['ret_pct']-s20['ret_pct']
    state='PRICE_FLOW_DIVERGENCE' if s30['flow']>=.60 and delta<=0 else 'NO_DIVERGENCE'
    return dict(out,state=state,ret_delta_pct=delta,flow30=s30['flow'],book_confirmed=False)
