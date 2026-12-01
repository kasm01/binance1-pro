from scanner.pilot_live_paper_engine_v1 import Portfolio,Signals
def candidate(t=1000):return dict(t=t,symbol='INJUSDT',direction='LONG',regime=1,noise=.2)
def test_four_profiles(tmp_path):
 books={n:Portfolio(n,tmp_path/(n+'.paper.sqlite'),lambda *a:None) for n in 'ABCD'}
 for b in books.values():
  b.admit(candidate(),1000);b.trade('INJUSDT',1249,100,1,False,1249,[])
  assert b.book.positions['1000:INJUSDT:LONG'].state=='OPEN_PENDING'
  b.trade('INJUSDT',1250,100,1,False,1250,[])
  assert b.db.snapshot()['active'][0]['state']=='OPEN'
  b.trade('INJUSDT',2250,99.6,1,True,2250,[])
 assert books['C'].book.positions['1000:INJUSDT:LONG'].reason=='MICRO_STOP'
 assert books['A'].book.positions['1000:INJUSDT:LONG'].state=='OPEN'
 c=books['C'];c.trade('INJUSDT',2499,99.5,1,True,2499,[]);assert not c.closed
 c.trade('INJUSDT',2500,99.5,1,True,2500,[]);assert len(c.closed)==1 and not c.db.snapshot()['active']
 for b in books.values():b.freeze('test',3000);b.db.close()
def test_early_and_freeze(tmp_path):
 b=Portfolio('B',tmp_path/'B.paper.sqlite',lambda *a:None)
 b.admit(candidate(),1000);b.trade('INJUSDT',1250,100,1,False,1250,[])
 b.trade('INJUSDT',21250,99.8,1,True,21250,[])
 assert b.book.positions['1000:INJUSDT:LONG'].reason=='EARLY'
 b.freeze('lost socket',21300);assert b.db.snapshot()['active'][0]['state']=='UNKNOWN'
 b.db.close()
def test_prearm():
 s=Signals(None);z=dict(regime=1,features=dict(prep_score=60))
 for i in range(5):assert not s.prepare('INJUSDT','LONG',60000*i,z)
 assert s.prepare('INJUSDT','LONG',300000,z)
 assert not s.prepare('INJUSDT','LONG',420000,z)
