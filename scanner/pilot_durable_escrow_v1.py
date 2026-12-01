"""C8 research escrow, multi-process SQLite transactions; never authorizes real orders.
No broker calls. Unknown or unprotected positions hold capacity across restart.
Amounts are integer micro-USDT; test budget only. Database must be local filesystem.
"""
import sqlite3,json,time,hashlib
from contextlib import contextmanager
from pathlib import Path
SYMBOLS=('PIEVERSEUSDT','ARIAUSDT','ELSAUSDT','PROMUSDT','VVVUSDT','INJUSDT','PHAROSUSDT','AKEUSDT','QNTUSDT','CAPUSDT')
class Escrow:
 def __init__(self,path):
  self.path=Path(path)
  if not self.path.name.endswith('.paper.sqlite'):raise ValueError('paper database required')
  self.db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
  self.db.row_factory=sqlite3.Row
  self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL');self.db.execute('PRAGMA busy_timeout=10000')
  self.db.executescript("""
  CREATE TABLE IF NOT EXISTS gate(id INTEGER PRIMARY KEY CHECK(id=1), epoch INTEGER NOT NULL, armed INTEGER NOT NULL, budget INTEGER NOT NULL, side_budget INTEGER NOT NULL, symbol_budget INTEGER NOT NULL, killed INTEGER NOT NULL DEFAULT 0);
  INSERT OR IGNORE INTO gate VALUES(1,0,0,0,0,0,0);
  CREATE TABLE IF NOT EXISTS orders(fence INTEGER PRIMARY KEY AUTOINCREMENT, intent TEXT UNIQUE NOT NULL, epoch INTEGER NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL, slot INTEGER NOT NULL, amount INTEGER NOT NULL, client_id TEXT UNIQUE NOT NULL, state TEXT NOT NULL, expires INTEGER NOT NULL, evidence TEXT);
  CREATE UNIQUE INDEX IF NOT EXISTS one_coin ON orders(symbol) WHERE state!='CLOSED';
  CREATE UNIQUE INDEX IF NOT EXISTS one_slot ON orders(side,slot) WHERE state!='CLOSED';
  CREATE TABLE IF NOT EXISTS journal(seq INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, intent TEXT, detail TEXT NOT NULL);
  """)
 @contextmanager
 def tx(self):
  self.db.execute('BEGIN IMMEDIATE')
  try:
   yield
   self.db.execute('COMMIT')
  except BaseException:
   self.db.execute('ROLLBACK');raise
 def _log(self,event,intent=None,detail=None):
  self.db.execute('INSERT INTO journal(event,intent,detail) VALUES(?,?,?)',(event,intent,json.dumps(detail or {},sort_keys=True)))
 def _gate(self):return self.db.execute('SELECT * FROM gate WHERE id=1').fetchone()
 def _active(self):return self.db.execute("SELECT * FROM orders WHERE state!='CLOSED'").fetchall()
 def _ans(self,state,reason,**kw):return dict(state=state,reason=reason,order_authorized=False,**kw)
 def begin(self):
  with self.tx():
   self.db.execute('UPDATE gate SET epoch=epoch+1,armed=0,budget=0,side_budget=0,symbol_budget=0,killed=0 WHERE id=1')
   # Any possibly submitted order is unresolved after process restart.
   self.db.execute("UPDATE orders SET state='UNKNOWN' WHERE state!='CLOSED'")
   epoch=self._gate()['epoch'];self._log('BEGIN',detail={'epoch':epoch})
   return epoch
 def arm_paper(self,epoch,budget,side_budget,symbol_budget):
  if any(type(x)!=int or x<=0 for x in (budget,side_budget,symbol_budget)) or not symbol_budget<=side_budget<=budget:raise ValueError('budget')
  with self.tx():
   g=self._gate()
   if g['epoch']!=epoch or epoch<=0 or g['killed'] or g['budget'] or self._active():return False
   self.db.execute('UPDATE gate SET armed=1,budget=?,side_budget=?,symbol_budget=? WHERE id=1',(budget,side_budget,symbol_budget));self._log('ARM_PAPER');return True
 def kill(self):
  with self.tx():
   self.db.execute('UPDATE gate SET armed=0,killed=1 WHERE id=1');self._log('KILL')
 def reserve(self,epoch,intent,symbol,side,amount,now,observed):
  if not isinstance(intent,str) or not intent or len(intent)>200 or symbol not in SYMBOLS or side not in ('LONG','SHORT') or type(amount)!=int or amount<=0 or type(now)!=int or type(observed)!=int or not 0<=now-observed<=3000:return self._ans('REJECT','INVALID')
  with self.tx():
   g=self._gate()
   if g['epoch']!=epoch or not g['armed']:return self._ans('REJECT','GATE')
   old=self.db.execute('SELECT * FROM orders WHERE intent=?',(intent,)).fetchone()
   if old:return self._ans('REJECT','DUPLICATE')
   a=self._active()
   if any(r['state'] in ('UNKNOWN','UNPROTECTED') for r in a):return self._ans('REJECT','GATE')
   if any(r['symbol']==symbol for r in a):return self._ans('REJECT','SYMBOL_BUSY')
   occupied={r['slot'] for r in a if r['side']==side}
   slot=next((i for i in range(1,5) if i not in occupied),None)
   if slot is None or len(a)>=8:return self._ans('REJECT','CAPACITY')
   if amount>g['symbol_budget'] or amount+sum(r['amount'] for r in a)>g['budget'] or amount+sum(r['amount'] for r in a if r['side']==side)>g['side_budget']:return self._ans('REJECT','BUDGET')
   cid='p8-'+hashlib.sha256(f'{epoch}:{intent}'.encode()).hexdigest()[:28]
   cur=self.db.execute("INSERT INTO orders(intent,epoch,symbol,side,slot,amount,client_id,state,expires) VALUES(?,?,?,?,?,?,?,'RESERVED',?)",(intent,epoch,symbol,side,slot,amount,cid,now+3000))
   fence=cur.lastrowid;self._log('RESERVE',intent,{'fence':fence,'epoch':epoch})
   return self._ans('RESERVED','PAPER_ONLY',fence=fence,client_id=cid)
 def transition(self,epoch,intent,fence,cid,action,now,evidence=None):
  # Evidence is synthetic test-only; no method can attest or submit real orders.
  with self.tx():
   g=self._gate();r=self.db.execute('SELECT * FROM orders WHERE intent=?',(intent,)).fetchone()
   if not r or g['epoch']!=epoch or r['epoch']!=epoch or r['fence']!=fence or r['client_id']!=cid:return self._ans('REJECT','FENCE')
   old=r['state'];new=None
   if action=='UNKNOWN' and old!='CLOSED':
    new='UNKNOWN';self.db.execute('UPDATE gate SET armed=0 WHERE id=1')
   elif action=='PAPER_SUBMIT' and old=='RESERVED' and g['armed'] and type(now)==int and r['expires']-3000<=now<=r['expires'] and not any(x['state'] in ('UNKNOWN','UNPROTECTED') for x in self._active()):new='OPEN_PENDING'
   elif action=='PAPER_FILL' and old=='OPEN_PENDING':
    # Filled without independently observed protection: freeze admissions.
    new='UNPROTECTED'
   elif action=='PAPER_PROTECTED' and old=='UNPROTECTED' and evidence=={'mock':True,'owned_stop':True,'exact_fill':True}:new='OPEN'
   elif action=='PAPER_EXIT' and old=='OPEN':new='EXIT_PENDING'
   elif action=='PAPER_FLAT' and old=='EXIT_PENDING' and evidence=={'mock':True,'flat':True,'exact_exit':True,'no_owned_orders':True}:new='CLOSED'
   if new is None:return self._ans('REJECT','STATE_OR_EVIDENCE')
   self.db.execute('UPDATE orders SET state=?,evidence=? WHERE intent=?',(new,json.dumps(evidence),intent));self._log(action,intent,{'from':old,'to':new})
   return self._ans(new,'PAPER_ONLY')
 def snapshot(self):
  with self.tx():
   return dict(gate=dict(self._gate()),active=[dict(r) for r in self._active()],order_authorized=False)
 def close(self):self.db.close()
