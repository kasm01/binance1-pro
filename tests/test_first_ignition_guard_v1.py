from scanner.first_ignition_guard_v1 import FirstIgnition
def c(t,d='LONG'):return dict(state='MICRO_CANDIDATE',close_ms=t,direction=d)
def test_episode():
 g=FirstIgnition()
 assert g.observe('A',c(5000))['state']=='WARMUP'
 assert g.observe('A',c(65000))['state']=='REPEAT_SUPPRESSED'
 assert g.observe('A',c(70000,'SHORT'))['state']=='REVERSAL_PENDING'
 assert g.observe('A',c(250000,'SHORT'))['state']=='FIRST_IGNITION'
def test_isolation_and_clock():
 g=FirstIgnition()
 g.observe('A',c(1000))
 assert g.observe('B',c(1000))['state']=='WARMUP'
 assert g.observe('A',c(1000))['state']=='UNVERIFIED'
 assert not g.observe('A',c(181000))['order_authorized']
