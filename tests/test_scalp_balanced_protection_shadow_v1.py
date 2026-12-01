from scanner.scalp_balanced_protection_shadow_v1 import replay,LADDERS
def rows(v):return [(i,t,p,1.,False) for i,(t,p) in enumerate(v)]
def test_no_five_minute_exit():
 r=replay(rows([(250,100),(300250,100.05),(500250,100.30),(501000,100.23),(501250,100.22),(1800250,100)]),0,'LONG',LADDERS['BALANCED'])
 assert r['reason']=='LOCK' and r['trigger_ms']>300250
def test_censored():
 r=replay(rows([(250,100),(300250,100.05),(1800250,100.05)]),0,'LONG',LADDERS['BALANCED'])
 assert r['state']=='OPEN_CENSORED' and 'exit_ms' not in r
def test_stop():
 r=replay(rows([(250,100),(500,99.5),(750,99.4),(1800250,100)]),0,'LONG',LADDERS['BALANCED'])
 assert r['reason']=='STOP'
def test_lock_monotonic():
 r=replay(rows([(250,100),(500,100.249),(750,100.25),(1000,100.21),(1250,100.20),(1800250,100)]),0,'LONG',LADDERS['BALANCED'])
 assert r['reason']=='LOCK' and r['lock']>=.428-1e-9
