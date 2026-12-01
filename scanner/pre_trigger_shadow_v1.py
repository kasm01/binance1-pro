"""Closed 1m precursor, research only; fixed symmetric thresholds."""
from statistics import median
from scanner.extreme_momentum_v1 import MS,number
from scanner.market_breadth_shadow_v1 import classify

def inspect_pre_trigger(symbol,bars,*,close_ms,context=None,preparation=None):
    base={'schema':'pre_trigger_shadow.v1','symbol':symbol,'state':'UNVERIFIED','direction':None,
          'ready':False,'telegram_ready':False,'order_authorized':False,'shadow_only':True}
    if type(close_ms) is not int or close_ms%MS or not isinstance(bars,list) or len(bars)<61:
        return dict(base,reason='history_or_clock')
    rows=bars[-61:]
    vals=[]
    for i,b in enumerate(rows):
        if not isinstance(b,dict) or b.get('t')!=close_ms-(61-i)*MS:
            return dict(base,reason='gap_partial_or_stale')
        o,h,l,c,q,buy=[number(b.get(k)) for k in ('o','h','l','c','quote_volume','taker_buy_quote_volume')]
        if None in (o,h,l,c,q,buy) or min(o,h,l,c)<=0 or l>min(o,c) or h<max(o,c,l) or q<=0 or not 0<=buy<=q:
            return dict(base,reason='invalid_ohlcv_flow')
        vals.append((o,h,l,c,q,buy))
    o,h,l,c,q,buy=vals[-1]
    ret=100*(c/vals[-2][3]-1); sign=1 if ret>0 else -1
    d='LONG' if sign==1 else 'SHORT'
    vol=q/median(x[4] for x in vals[:-1]); flow=sign*(2*buy/q-1)
    result=dict(base,state='NO_PRE_TRIGGER',ret1_pct=ret,volume_ratio1=vol,directional_flow1=flow,
                close_ms=close_ms,direction=d)
    if abs(ret)<.15 or vol<1.5 or flow<.20:
        return dict(result,reason='threshold_not_met')
    market='UNVERIFIED'
    if isinstance(context,dict) and context.get('close_ms')==close_ms:
        market=classify(context,symbol,d)
    prep='UNVERIFIED'
    if isinstance(preparation,dict) and type(preparation.get('close_ms')) is int and 5*MS<=close_ms-preparation['close_ms']<=45*MS:
        prep=preparation.get('mode','UNKNOWN') if preparation.get('direction')==d else 'OPPOSITE'
    return dict(result,state='PRE_TRIGGER_SHADOW',reason='1m_price_volume_flow',market_context=market,
                preparation_context=prep)
