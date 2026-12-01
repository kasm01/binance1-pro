from scanner.pilot_context_hazard_v1 import *
def test_market_excludes_self_and_stale():
 names=list('ABCDEFGHIJ');t=360000
 h={s:[{'t':i*60000,'c':100+i*.1} for i in range(6)] for s in names}
 a=market_context(h,'A','LONG',t,names)
 assert a['state']=='COMMON_ALIGNED' and a['peer_count']==9
 h['B']=[];h['C']=[]
 assert market_context(h,'A','LONG',t,names)['state']=='UNVERIFIED'
def test_symmetric_hazard():
 a={'flow':.1,'ret_pct':.1};b={'flow':.8,'ret_pct':.2};c={'flow':.9,'ret_pct':.15}
 d=hazard20(a,b,True);assert d['state']=='PENDING'
 assert hazard30(d,b,c)['state']=='REBOUND_CAUTION'
 assert absorption(b,c)['state']=='PRICE_FLOW_DIVERGENCE'
 assert hazard30(d,b,None)['state']=='INSUFFICIENT'
def test_snapshot_no_future():
 rows=[(0,100,1,False),(4000,101,1,False),(6000,200,1,False)]
 a=snapshot(rows,0,5,'LONG',True);b=snapshot(rows,0,5,'SHORT',True)
 assert a['price']==101 and a['ret_pct']==-b['ret_pct'] and a['flow']==-b['flow']
