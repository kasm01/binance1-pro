from scanner.pilot_signal_only_v1 import PilotEngine,PILOT,MS
def rows(n=180):
 return [[i*MS,100,101,99,100,100,(i+1)*MS-1,10000,20,50,5000,0] for i in range(n)]
def test_shared_universe():
 e=PilotEngine();assert len(PILOT)==len(set(PILOT))==10
 assert set(e.bus.raw)==set(PILOT)
 assert e.evaluate('BTCUSDT',[],180*MS,5)['state']=='UNVERIFIED'
def test_no_authority_and_dedup():
 e=PilotEngine();s=PILOT[0];t=180*MS
 assert e.bus.bootstrap(s,rows(),t)
 trades=[(t,100,1,False),(t+4000,100.2,1,False)]
 a=e.evaluate(s,trades,t,5,coverage_verified=True)
 assert a['state']=='RESEARCH_CANDIDATE' and a['direction']=='LONG'
 assert set(a['sides'])=={'LONG','SHORT'} and not a['order_authorized'] and not a['telegram_ready']
 assert a['sides']['LONG']['model']['1m']['state']=='UNAVAILABLE'
 assert e.evaluate(s,trades,t,10,coverage_verified=True)['state']=='MINUTE_ALREADY_OBSERVED'
def test_no_coverage_or_stale():
 e=PilotEngine();s=PILOT[0];t=180*MS
 assert e.bus.bootstrap(s,rows(),t)
 assert e.evaluate(s,[(t,100,1,False),(t+4000,101,1,False)],t,5)['state']=='NO_UNIQUE_CANDIDATE'
 assert e.evaluate(s,[],t+MS,5)['state']=='UNVERIFIED'
