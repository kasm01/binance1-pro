"""Pure, synchronized market context; no network or order authority."""
from statistics import median
from scanner.extreme_momentum_v1 import MS, number

def snapshot(histories, universe, *, close_ms):
    base={'schema':'market_breadth_shadow.v1','close_ms':close_ms,'state':'UNVERIFIED',
          'ready':False,'order_authorized':False,'telegram_ready':False}
    if type(close_ms) is not int or close_ms%MS or not universe or len(set(universe))!=len(universe):
        return base
    metrics={}
    for symbol in set(universe)|{'BTCUSDT','ETHUSDT'}:
        bars=histories.get(symbol,[])
        rows=[b for b in bars if b['t']+MS<=close_ms][-61:]
        if len(rows)!=61 or any(b['t']+MS!=close_ms-(60-i)*MS for i,b in enumerate(rows)):continue
        prices=[number(b.get('c')) for b in rows]
        if any(p is None or p<=0 for p in prices):continue
        q=[number(b.get('quote_volume')) for b in rows[-15:]]
        buy=[number(b.get('taker_buy_quote_volume')) for b in rows[-15:]]
        if any(a is None or z is None or a<0 or not 0<=z<=a for a,z in zip(q,buy)) or sum(q)<=0:continue
        metrics[symbol]={'returns':{h:100*(prices[-1]/prices[-1-h]-1) for h in (15,30,60)},'flow':2*sum(buy)/sum(q)-1}
    valid=[metrics[s] for s in universe if s in metrics]
    base.update(coverage=len(valid)/len(universe),valid_symbols=len(valid),expected_symbols=len(universe))
    if len(valid)<.9*len(universe) or not all(s in metrics for s in ('BTCUSDT','ETHUSDT')):return base
    med={h:median(m['returns'][h] for m in valid) for h in (15,30,60)}
    up=sum(m['returns'][15]>0 for m in valid)/len(valid)
    down=sum(m['returns'][15]<0 for m in valid)/len(valid)
    flow=median(m['flow'] for m in valid)
    # Fixed research hypothesis, not calibrated.
    direction='NEUTRAL'
    for sign,name in [(1,'LONG'),(-1,'SHORT')]:
        if all(sign*med[h]>0 for h in (15,30)) and (up if sign==1 else down)>=.60 and all(sign*metrics[s]['returns'][30]>0 for s in ('BTCUSDT','ETHUSDT')):
            direction=name
    return dict(base,state='VERIFIED',direction=direction,median_returns=med,up_fraction=up,down_fraction=down,median_taker_flow=flow,benchmarks={s:metrics[s] for s in ('BTCUSDT','ETHUSDT')},per_symbol=metrics)

def classify(context,symbol,direction):
    if context.get('state')!='VERIFIED' or symbol not in context.get('per_symbol',{}) or direction not in ('LONG','SHORT'):return 'UNVERIFIED'
    sign=1 if direction=='LONG' else -1
    relative=sign*(context['per_symbol'][symbol]['returns'][15]-context['median_returns'][15])
    if context['direction']==direction:return 'ALIGNED'
    if context['direction']=='NEUTRAL':return 'NEUTRAL'
    return 'COUNTER_RELATIVE_STRENGTH' if relative>=.30 else 'COUNTER_WEAK'
