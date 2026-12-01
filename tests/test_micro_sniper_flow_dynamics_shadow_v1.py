from scanner.micro_sniper_flow_dynamics_shadow_v1 import dynamics
def sample():
 return [(1,100,100.,1.,True),(2,400,99.99,1.,True),(3,600,100.,2.,False),(4,900,100.02,2.,False)]
def test_disjoint():
 x=dynamics(sample(),0,1000,'LONG');assert x['flow_first']==-1 and x['flow_second']==1 and x['flow_delta']==2
def test_future():
 a=sample();assert dynamics(a,0,1000,'LONG')==dynamics(a+[(5,1000,500.,100.,False)],0,1000,'LONG')
def test_gap():
 assert dynamics(sample()[:1]+sample()[2:],0,1000,'LONG') is None
def test_short():
 a=sample();x=dynamics(a,0,1000,'LONG');y=dynamics(a,0,1000,'SHORT');assert x['flow_delta']==-y['flow_delta'] and x['efficiency']==-y['efficiency']
def test_sparse():
 assert dynamics(sample()[:3],0,1000,'LONG') is None
