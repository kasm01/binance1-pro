"""Closed-bar ignition features; research only."""
from statistics import median
from scanner.extreme_momentum_v1 import MS,number

def inspect_ignition(bars,direction,*,close_ms):
    base=dict(state='UNVERIFIED',ready=False,telegram_ready=False,order_authorized=False)
    if not isinstance(bars,list) or len(bars)<61 or direction not in ('LONG','SHORT') or type(close_ms) is not int or close_ms%MS:return base
    r=bars[-61:]; s=1 if direction=='LONG' else -1
    for i,b in enumerate(r):
        if not isinstance(b,dict) or b.get('t')!=close_ms-(61-i)*MS:return base
        o,h,l,c,q,f=[number(b.get(k)) for k in ('o','h','l','c','quote_volume','taker_buy_quote_volume')]
        if None in (o,h,l,c,q,f) or min(o,h,l,c,q)<=0 or not 0<=f<=q or l>min(o,c) or h<max(o,c,l):return base
    def width(w):return 100*(max(b['h'] for b in w)-min(b['l'] for b in w))/w[0]['c']
    def flow(w):return s*(2*sum(b['taker_buy_quote_volume'] for b in w)/sum(b['quote_volume'] for b in w)-1)
    def change(a,b):return s*100*(r[b]['c']/r[a]['c']-1)
    noise=median(100*(b['h']-b['l'])/b['c'] for b in r[-61:-1])
    if noise<=0:return base
    prior=r[-11:-1]; level=max(b['h'] for b in prior) if s==1 else min(b['l'] for b in prior)
    dist=s*100*(r[-1]['c']/level-1)
    oldlevel=max(b['h'] for b in r[-12:-2]) if s==1 else min(b['l'] for b in r[-12:-2])
    first=dist>0 and s*(r[-2]['c']-oldlevel)<=0
    comp=width(prior)/max(width(r[-31:-11]),noise)
    prior5=change(-7,-2); prior15=change(-17,-2)
    return dict(base,state='VERIFIED',compression=comp,first_break=first,break_pct=dist,
        break_noise=dist/noise,prior5_noise=prior5/noise,prior15_noise=prior15/noise,
        impulse_noise=change(-2,-1)/noise,preflow=flow(r[-6:-1]),
        preflow_delta=flow(r[-6:-1])-flow(r[-11:-6]),flow1=flow(r[-1:]))
