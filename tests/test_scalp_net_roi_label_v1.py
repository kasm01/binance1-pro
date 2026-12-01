from scanner.scalp_net_roi_label_v1 import payoff
def test_stop_overshoot():
 r=[(1,1250,100),(2,1251,99),(3,1501,96),(4,61250,96)]
 a=payoff(r,1000,'LONG',.2,.75,60)
 assert a['state']=='MEASURED' and a['reason']=='STOP'
 assert abs(a['roi']+8.28)<1e-8 and abs(a['stop_overshoot']-1.25)<1e-8
 assert abs(a['exit_drift']+6)<1e-8 and a['latency_ms']==250
def test_short_lock():
 r=[(1,1250,100),(2,1500,99),(3,1600,99.5),(4,1850,99.6),(5,61250,100)]
 a=payoff(r,1000,'SHORT',.2,.75,60)
 assert a['reason']=='LOCK' and a['mfe']>a['roi']>0
def test_no_future_fill():
 r=[(1,1250,100),(2,1251,99),(3,61250,100)]
 assert payoff(r,1000,'LONG',.2,.75,60)['reason']=='EXIT_MISSING'
def test_gap_after_time_trigger():
 r=[(1,1250,100),(2,61250,100),(4,61500,100)]
 assert payoff(r,1000,'LONG',.2,.75,60)['reason']=='EXIT_GAP'
