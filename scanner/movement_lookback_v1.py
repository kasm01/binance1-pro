"""45 closed 1m bars: descriptive causal path, not a directional veto."""
from statistics import median
from math import isfinite
MS=60000
def inspect_lookback(bars,close_ms,direction):
    out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
    if direction not in ('LONG','SHORT') or type(close_ms) is not int or close_ms%MS or len(bars)<45:return out
    a=bars[-45:];sg=1 if direction=='LONG' else -1
    try:
        for i,b in enumerate(a):
            if b['t']!=close_ms-(45-i)*MS:return out
            o,h,l,c,q,f=[float(b[k]) for k in ('o','h','l','c','quote_volume','taker_buy_quote_volume')]
            if not all(map(isfinite,(o,h,l,c,q,f))) or min(o,h,l,c)<=0 or l>min(o,c) or h<max(o,c) or q<=0 or not 0<=f<=q:return out
        def section(x):
            p=[x[0]['o']]+[b['c'] for b in x]
            increments=[sg*100*(v/u-1) for u,v in zip(p,p[1:])]
            q=sum(b['quote_volume'] for b in x)
            ret=sg*100*(p[-1]/p[0]-1)
            return dict(ret=ret,flow=sg*(2*sum(b['taker_buy_quote_volume'] for b in x)/q-1),quote_per_min=q/len(x),efficiency=sum(increments)/max(sum(map(abs,increments)),1e-12),up_fraction=sum(v>0 for v in increments)/len(x),range_pct=100*(max(b['h'] for b in x)/min(b['l'] for b in x)-1))
        # disjoint phases, plus short rolling windows
        phases=[section(a[:15]),section(a[15:30]),section(a[30:40]),section(a[40:])]
        recent=section(a[-3:]);last=section(a[-1:]);old=section(a[-10:-5])
        noise=median(100*(b['h']/b['l']-1) for b in a[:-5])
        vol=phases[-1]['quote_per_min']/median(b['quote_volume'] for b in a[:-5])
        flow_delta=phases[-1]['flow']-old['flow']
        extension=phases[-1]['ret']/max(noise,1e-9)
        return dict(out,state='LOOKBACK_EVIDENCE',phases=phases,recent3=recent,last1=last,flow_delta5=flow_delta,volume_ratio5=vol,extension5_noise=extension,prior_noise_pct=noise,ret15=section(a[-15:])['ret'])
    except (KeyError,ValueError,TypeError,ZeroDivisionError):return out
