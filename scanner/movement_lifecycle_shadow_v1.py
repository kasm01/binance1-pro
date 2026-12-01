"""Causal movement phase evidence; not an entry gate.
All price/flow calculations use closed bars or prints before the cutoff."""
from math import isfinite
from scanner.pilot_context_hazard_v1 import snapshot
from scanner.movement_lookback_v1 import inspect_lookback
def inspect_phase(bars,trades,minute,seconds,direction,coverage=False):
    out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
    if seconds not in (5,10,15,20,30,36) or direction not in ('LONG','SHORT'):return out
    z=inspect_lookback(bars,minute,direction)
    a=snapshot(trades,minute,seconds,direction,coverage)
    if z['state']!='LOOKBACK_EVIDENCE' or not a:return out
    sg=1 if direction=='LONG' else -1
    noise=z['prior_noise_pct']
    if not isfinite(noise) or noise<=0:return out
    # Current partial move measured from previous closed price, not first print.
    last=bars[-1]['c'];total=sg*100*(a['price']/last-1)
    ext=(z['phases'][-1]['ret']+total)/noise
    prior=z['recent3']['ret']/noise
    prev=snapshot(trades,minute,seconds-5,direction,coverage) if seconds>5 else None
    cut=minute+seconds*1000
    chunk=[r for r in trades if cut-5000<=r[0]<cut]
    segment=None
    if prev and chunk:
        q=sum(p*v for t,p,v,m in chunk)
        if q>0:
            segment=dict(flow=sg*sum(p*v*(-1 if m else 1) for t,p,v,m in chunk)/q,ret_pct=sg*100*(a['price']/prev['price']-1),quote=q)
    if segment and segment['flow']>=.4 and segment['ret_pct']<=0:state='DIVERGENCE_CAUTION'
    elif ext>3:state='EXTENSION_CAUTION'
    elif a['ret_pct']>=.10 and a['flow']>=.2:
        if prior<=-1:state='REVERSAL_ATTEMPT'
        elif prior<=1:state='EARLY_IMPULSE'
        else:state='CONTINUATION_IMPULSE'
    else:state='OBSERVE'
    return dict(out,state=state,cutoff_ms=cut,prior3_noise=prior,extension5_partial_noise=ext,partial_return_pct=total,micro=a,segment5=segment)
