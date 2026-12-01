from scanner.movement_lookback_v1 import inspect_lookback,MS
def bars():
 return [dict(t=i*MS,o=100,h=101,l=99,c=100.2,quote_volume=100,taker_buy_quote_volume=60) for i in range(45)]
def test_symmetry():
 b=bars();a=inspect_lookback(b,45*MS,'LONG');z=inspect_lookback(b,45*MS,'SHORT')
 assert a['state']=='LOOKBACK_EVIDENCE' and a['phases'][0]['ret']==-z['phases'][0]['ret']
 assert a['phases'][0]['flow']==-z['phases'][0]['flow'] and not a['order_authorized']
def test_gap_future_missing():
 b=bars();assert inspect_lookback(b,44*MS,'LONG')['state']=='UNVERIFIED'
 b[10]['t']+=MS;assert inspect_lookback(b,45*MS,'LONG')['state']=='UNVERIFIED'
 b=bars();del b[-1]['taker_buy_quote_volume'];assert inspect_lookback(b,45*MS,'LONG')['state']=='UNVERIFIED'
