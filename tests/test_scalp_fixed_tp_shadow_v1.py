from scanner.scalp_fixed_tp_shadow_v1 import fixed_payoff
def rows(prices):return [(i,t,p,1.,False) for i,(t,p) in enumerate(prices)]
def test_tp():
 r=fixed_payoff(rows([(250,100),(500,100.18),(750,100.19),(300250,100)]),0,'LONG')
 assert r['reason']=='TP' and abs(r['roi']-.10)<1e-9
def test_no_trail():
 r=fixed_payoff(rows([(250,100),(500,100.17),(750,100.05),(300250,100.02),(300500,100.02)]),0,'LONG')
 assert r['reason']=='TIME'
def test_stop():
 r=fixed_payoff(rows([(250,100),(500,100.4),(750,100.5),(300250,100)]),0,'SHORT')
 assert r['reason']=='STOP'
def test_missing():
 assert fixed_payoff(rows([(250,100),(500,101)]),0,'LONG')['state']=='UNAVAILABLE'
