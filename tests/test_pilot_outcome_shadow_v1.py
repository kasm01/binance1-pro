from scanner.pilot_outcome_shadow_v1 import measure
def test_actual_observation_and_pending():
 c={'direction':'LONG','t':0,'observed_ms':200}
 a=measure(c,[(100,99),(300,100),(60300,101)],60300,delays=(0,),horizons=(1,3))
 assert a['0']['entry_t']==300 and abs(a['0']['horizons']['1']['net_pct']-.86)<1e-8
 assert a['0']['horizons']['3']['state']=='PENDING'
def test_short_and_stale():
 c={'direction':'SHORT','observed_ms':0}
 a=measure(c,[(0,100),(60000,99)],60000,delays=(0,10),horizons=(1,))
 assert abs(a['0']['horizons']['1']['gross_pct']-1)<1e-8
 assert a['10']['state']=='ENTRY_UNAVAILABLE'
