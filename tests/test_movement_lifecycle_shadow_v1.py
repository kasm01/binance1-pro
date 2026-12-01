from scanner.movement_lifecycle_shadow_v1 import inspect_phase
M=60000
def bars():
 return [dict(t=i*M,o=100,h=100.1,l=99.9,c=100,quote_volume=100,taker_buy_quote_volume=50) for i in range(45)]
def test_early_and_future():
 t=45*M;b=bars();r=[(t,100,1,False),(t+4000,100.2,1,False),(t+6000,150,1,False)]
 a=inspect_phase(b,r,t,5,'LONG',True)
 assert a['state']=='EARLY_IMPULSE' and a['micro']['price']==100.2 and not a['telegram_ready']
 assert inspect_phase(b,r,t,5,'LONG')['state']=='UNVERIFIED'
def test_divergence():
 t=45*M;r=[(t,100,1,False),(t+4000,100.3,1,False),(t+6000,100.2,5,False),(t+9000,100.1,5,False)]
 assert inspect_phase(bars(),r,t,10,'LONG',True)['state']=='DIVERGENCE_CAUTION'
