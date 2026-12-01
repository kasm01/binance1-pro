from multiprocessing import get_context
from scanner.pilot_durable_escrow_v1 import Escrow,SYMBOLS
def attempt(args):
 p,e,i,s,d,amt=args
 b=Escrow(p)
 try:return b.reserve(e,str(i),s,d,amt,1000,1000)
 finally:b.close()
def setup(tmp_path):
 p=tmp_path/'risk.paper.sqlite';b=Escrow(p);e=b.begin();assert b.arm_paper(e,1600,800,200);return p,b,e
def test_process_race(tmp_path):
 p,b,e=setup(tmp_path)
 with get_context('spawn').Pool(4) as pool:
  a=pool.map(attempt,[(p,e,i,'INJUSDT','LONG' if i%2 else 'SHORT',200) for i in range(24)])
 assert sum(x['state']=='RESERVED' for x in a)==1
 assert len(b.snapshot()['active'])==1;b.close()
def test_eight_slots(tmp_path):
 p,b,e=setup(tmp_path)
 for i,s in enumerate(SYMBOLS[:8]):assert b.reserve(e,str(i),s,'LONG' if i<4 else 'SHORT',200,1000,1000)['state']=='RESERVED'
 assert b.reserve(e,'9',SYMBOLS[8],'SHORT',200,1000,1000)['reason']=='CAPACITY';b.close()
def test_budget(tmp_path):
 p,b,e=setup(tmp_path)
 assert b.reserve(e,'x',SYMBOLS[0],'LONG',201,1000,1000)['reason']=='BUDGET'
 assert b.reserve(e,'y',SYMBOLS[0],'LONG',200,5000,1000)['reason']=='INVALID';b.close()
def test_unknown_restart(tmp_path):
 p,b,e=setup(tmp_path);r=b.reserve(e,'x','INJUSDT','LONG',200,1000,1000)
 args=(e,'x',r['fence'],r['client_id'])
 assert b.transition(*args,'PAPER_SUBMIT',1001)['state']=='OPEN_PENDING'
 b.close();b=Escrow(p);new=b.begin()
 assert new>e and b.snapshot()['active'][0]['state']=='UNKNOWN'
 assert not b.arm_paper(new,1600,800,200)
 assert b.transition(*args,'PAPER_FILL',1002)['reason']=='FENCE'
 assert b.reserve(new,'y','CAPUSDT','SHORT',200,1000,1000)['reason']=='GATE';b.close()
def test_protection_close(tmp_path):
 p,b,e=setup(tmp_path);r=b.reserve(e,'x','INJUSDT','LONG',200,1000,1000);a=(e,'x',r['fence'],r['client_id'])
 assert b.transition(*a,'PAPER_SUBMIT',1001)['state']=='OPEN_PENDING'
 assert b.transition(*a,'PAPER_FILL',1002)['state']=='UNPROTECTED'
 assert b.reserve(e,'y','CAPUSDT','LONG',200,1002,1002)['reason']=='GATE'
 assert b.transition(*a,'PAPER_PROTECTED',1003,{'mock':True})['state']=='REJECT'
 assert b.transition(*a,'PAPER_PROTECTED',1003,{'mock':True,'owned_stop':True,'exact_fill':True})['state']=='OPEN'
 assert b.transition(*a,'PAPER_EXIT',1004)['state']=='EXIT_PENDING'
 assert b.transition(*a,'PAPER_FLAT',1005,{'mock':True,'flat':True})['state']=='REJECT'
 assert len(b.snapshot()['active'])==1
 assert b.transition(*a,'PAPER_FLAT',1005,{'mock':True,'flat':True,'exact_exit':True,'no_owned_orders':True})['state']=='CLOSED'
 assert not b.snapshot()['active'];b.close()
def test_kill_expiry(tmp_path):
 p,b,e=setup(tmp_path);r=b.reserve(e,'x','INJUSDT','LONG',200,1000,1000);a=(e,'x',r['fence'],r['client_id'])
 assert b.transition(*a,'PAPER_SUBMIT',4001)['state']=='REJECT'
 b.kill();assert b.transition(*a,'PAPER_SUBMIT',1001)['state']=='REJECT'
 assert len(b.snapshot()['active'])==1;b.close()
def test_protected_allows_next_slot_but_not_killed(tmp_path):
 p,b,e=setup(tmp_path);r=b.reserve(e,'x','INJUSDT','LONG',200,1000,1000);a=(e,'x',r['fence'],r['client_id'])
 assert b.transition(*a,'PAPER_SUBMIT',1001)['state']=='OPEN_PENDING'
 assert b.transition(*a,'PAPER_FILL',1002)['state']=='UNPROTECTED'
 assert b.reserve(e,'y','CAPUSDT','SHORT',200,1002,1002)['reason']=='GATE'
 assert b.transition(*a,'PAPER_PROTECTED',1003,{'mock':True,'owned_stop':True,'exact_fill':True})['state']=='OPEN'
 r2=b.reserve(e,'y','CAPUSDT','SHORT',200,1003,1003);assert r2['state']=='RESERVED'
 a2=(e,'y',r2['fence'],r2['client_id'])
 assert b.transition(*a2,'PAPER_SUBMIT',1004)['state']=='OPEN_PENDING'
 b.kill()
 assert b.transition(*a2,'PAPER_FILL',1005)['state']=='UNPROTECTED'
 assert b.transition(*a2,'PAPER_PROTECTED',1006,{'mock':True,'owned_stop':True,'exact_fill':True})['state']=='OPEN'
 assert b.reserve(e,'z','ARIAUSDT','LONG',200,1006,1006)['reason']=='GATE'
 assert not b.arm_paper(e,1600,800,200)
 b.close()
def crash_after_pending(path,epoch):
 import os
 b=Escrow(path);r=b.reserve(epoch,'crash','INJUSDT','LONG',200,1000,1000)
 assert b.transition(epoch,'crash',r['fence'],r['client_id'],'PAPER_SUBMIT',1001)['state']=='OPEN_PENDING'
 os._exit(37)
def test_abrupt_process_death(tmp_path):
 p,b,e=setup(tmp_path);b.close()
 proc=get_context('spawn').Process(target=crash_after_pending,args=(p,e));proc.start();proc.join(10)
 assert proc.exitcode==37
 b=Escrow(p);assert b.snapshot()['active'][0]['state']=='OPEN_PENDING'
 new=b.begin();assert new>e and b.snapshot()['active'][0]['state']=='UNKNOWN'
 assert not b.arm_paper(new,1600,800,200);b.close()
def test_kill_latched_flat(tmp_path):
 p,b,e=setup(tmp_path);b.kill()
 assert not b.arm_paper(e,1600,800,200)
 assert b.reserve(e,'x','INJUSDT','LONG',200,1000,1000)['reason']=='GATE'
 new=b.begin();assert new>e and b.arm_paper(new,1600,800,200);b.close()
