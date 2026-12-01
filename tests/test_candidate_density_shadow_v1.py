import pytest
from scanner.candidate_density_shadow_v1 import CandidateDensity,apply_density
def test_same_time_and_prior_only():
 d=CandidateDensity(['A','B'])
 a=d.observe_batch(1000,[('A','LONG','REVERSAL'),('B','LONG','CONTINUATION')])
 assert all(x['counts']['15']['total']==0 for x in a.values())
 b=d.observe_batch(2000,[('A','LONG','REVERSAL')])[('A','LONG','REVERSAL')]
 assert b['counts']['15']['total']==2 and b['counts']['15']['same_coin']==1
 assert 1< b['threshold_multiplier']<=1.15
 assert .3<apply_density(.3,b)<=.345
 with pytest.raises(ValueError):d.observe_batch(2000,[])
def test_expiry_and_no_quota():
 d=CandidateDensity(['A'])
 for t in range(1,101):
  z=d.observe_batch(t,[('A','SHORT','REVERSAL')])
 assert z[('A','SHORT','REVERSAL')]['threshold_multiplier']<=1.15
 z=d.observe_batch(3600101,[('A','SHORT','REVERSAL')])
 assert z[('A','SHORT','REVERSAL')]['counts']['60']['total']==0
