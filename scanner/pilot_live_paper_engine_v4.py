"""Bounded public market-data paper engine, four independent simulated books.
Closed 1m entries only, causal trade-print fills. No authenticated exchange clients.
New run directory required; restart quarantine is not position recovery.
"""
import asyncio, argparse, bisect, json, math, time, uuid
from pathlib import Path
from collections import deque, defaultdict, Counter
import numpy as np
import requests, websockets
from scanner.pilot_runtime_features_v1 import features
from scanner.pilot_model_package_v1 import ModelPackage,FEATURES
from scanner.adaptive_market_gate_shadow_v1 import intensity_quantile
from scanner.pilot_paper_lifecycle_v1 import PaperBook
from scanner.pilot_durable_escrow_v1 import Escrow,SYMBOLS
from scanner.pilot_journal_v1 import PilotJournal
from scanner.micro_sniper_signal_shadow_v1 import inspect as micro_inspect
from concurrent.futures import ThreadPoolExecutor
PROFILES={'A':(2,False,()),'B':(1.25,False,(20,)),'C':(2,True,(20,)),'D':(2,False,(10,20,30,60))}
BASE='https://fapi.binance.com/fapi/v1/'
IGN={'BREAKOUT','REVERSAL_IGNITION','CONTINUATION_IGNITION'}
class Signals:
 def __init__(self,package):
  self.package=package;self.arms={};self.history=defaultdict(deque);self.last={}
 def prepare(self,s,d,t,z):
  key=s,d
  if key in self.last and self.last[key]>=t:raise ValueError('duplicate bar')
  a=self.arms.get(key)
  if self.last.get(key,t-60000)!=t-60000:a=None
  self.last[key]=t
  if z is None:self.arms.pop(key,None);return False
  reg=z['regime'];score=z['features']['prep_score']
  if reg==0 or (a and (a[1]!=reg or t-a[0]>=45*60000)):a=None
  strong=score>=50
  if reg==0 or (not strong and (a is None or a[2]>=3 or score<40)):
   self.arms.pop(key,None);return False
  if a is None:a=(t,reg,0)
  a=(a[0],reg,0 if strong else a[2]+1);self.arms[key]=a
  return strong and t-a[0]>=5*60000
 def score_batch(self,s,d,items):
  # Batch prediction during bootstrap; scalar feature contract remains identical.
  for reg in (-1,1):
   a=[(t,z) for t,z in items if z and z['regime']==reg]
   if not a:continue
   scores=self.package.models[d,reg].predict_proba(np.array([list(z['features'].values()) for _,z in a]))[:,1]
   self.history[s,d,reg].extend((t,float(v)) for (t,_),v in zip(a,scores))
 def decide(self,s,d,t,z,market):
  armed=self.prepare(s,d,t,z)
  if z is None or not z['regime']:return None
  f=z['features'];r=z['regime'];h=self.history[s,d,r]
  hour=t//3600000*3600000
  while h and h[0][0]<hour-86400000:h.popleft()
  prior=[v for ts,v in h if ts<hour]
  q,phase=intensity_quantile(z['r5'],z['r45'],f['volume5'],abs(f['ret5'])/max(z['r45'],1e-9),f['flow5'],market)
  result=self.package.score(s,d,r,f,q,prior);h.append((t,result['score']))
  return dict(symbol=s,direction=d,t=t,regime=r,noise=f['noise'],armed=armed,ignition=z['ignition'],phase=phase,history_n=len(prior),quantile=q,**result,candidate=armed and result['passed'] and z['ignition'] in IGN)
class Portfolio:
 def __init__(self,name,path,emit):
  self.name=name;self.emit=emit;self.book=PaperBook();self.db=Escrow(path)
  self.epoch=self.db.begin()
  if not self.db.arm_paper(self.epoch,3200_000000,1600_000000,400_000000):raise ValueError('unresolved escrow')
  self.pending={};self.meta={};self.closed=[];self.reject=Counter();self.frozen=False
 def transition(self,id,action,t,evidence=None):
  m=self.meta[id];v=self.db.transition(self.epoch,id,m['fence'],m['client_id'],action,t,evidence)
  if v['state']=='REJECT':raise RuntimeError('escrow '+v['reason'])
  return v
 def admit(self,a,now):
  if self.frozen:return
  id=f"{a['t']}:{a['symbol']}:{a['direction']}"
  z=self.book.reserve(id,a['symbol'],a['direction'],a['regime'],a['noise'],now,a['t'])
  if z!='RESERVED':self.reject[z]+=1;return
  p=self.book.positions[id]
  v=self.db.reserve(self.epoch,id,p.symbol,p.direction,math.ceil(p.notional*1e6),now,a['t'])
  if v['state']!='RESERVED':
   del self.book.positions[id];self.reject[v['reason']]+=1;return
  self.meta[id]=dict(v,check=0,ticks=deque(),eligible=now+250)
  self.transition(id,'PAPER_SUBMIT',now);self.book.submit(id);self.pending[p.symbol]=id
  self.emit('RESERVED',dict(profile=self.name,id=id,notional=p.notional,decision=a))
 def freeze(self,reason,now):
  if self.frozen:return
  self.frozen=True;self.db.kill()
  for id in list(self.meta):self.transition(id,'UNKNOWN',now)
  self.emit('FREEZE',dict(profile=self.name,reason=reason,active=len(self.meta)))
 def trade(self,s,t,price,qty,maker,receipt,bars):
  if self.frozen:return
  id=self.pending.get(s)
  if not id:return
  p=self.book.positions[id];m=self.meta[id]
  if p.state in ('OPEN_PENDING','EXIT_PENDING'):
   if t<m['eligible']:return
   if t>m['eligible']+5000:self.freeze('fill timeout',receipt);return
   if p.state=='OPEN_PENDING':
    self.transition(id,'PAPER_FILL',receipt)
    self.book.fill_open(id,price,t)
    self.transition(id,'PAPER_PROTECTED',receipt,{'mock':True,'owned_stop':True,'exact_fill':True})
    p.manager.stop=PROFILES[self.name][0]
    self.emit('OPEN',dict(profile=self.name,id=id,t=t,price=price,notional=p.notional,simulated_stop=True))
   else:
    pnl=p.notional*((1 if p.direction=='LONG' else -1)*(price/p.price-1)-.0014)
    self.transition(id,'PAPER_FLAT',receipt,{'mock':True,'flat':True,'exact_exit':True,'no_owned_orders':True})
    z=self.book.fill_close(id,price,t)
    z.update(profile=self.name,symbol=s,direction=p.direction,roi=pnl/p.notional*200,entry=p.price,exit=price,entry_t=p.opened_ms,exit_t=t,peak=p.manager.peak)
    self.closed.append(z);self.emit('CLOSED',z);del self.pending[s];del self.meta[id]
   return
  if p.state!='OPEN':return
  sg=1 if p.direction=='LONG' else -1;age=(t-p.opened_ms)/1000;roi=sg*200*(price/p.price-1)
  ticks=m['ticks'];ticks.append((t,price,qty, maker))
  while ticks and ticks[0][0]<t-10000:ticks.popleft()
  reason=self.book.tick(id,price,t);stop,micro,checks=PROFILES[self.name]
  if not reason and micro and age<=10 and roi<=-.75:reason='MICRO_STOP'
  if not reason and m['check']<len(checks) and age>=checks[m['check']]:
   while m['check']<len(checks) and age>=checks[m['check']]:m['check']+=1
   bad=p.manager.peak<p.manager.levels[0][0] and roi<=-.30
   if self.name=='D':
    total=sum(x[1]*x[2] for x in ticks);signed=sum((-1 if x[3] else 1)*x[1]*x[2] for x in ticks)
    bad=bad and len(ticks)>=5 and total>0 and t-ticks[0][0]>=5000 and sg*signed/total<=-.2 and sg*100*(price/ticks[0][1]-1)<=-.1
   if bad:reason='EARLY'
  boundary=t//60000*60000
  if not reason and p.regime==1 and age>=120 and m.get('stall_boundary')!=boundary and len(bars)>=3 and int(bars[-1][0])+60000==boundary:
   m['stall_boundary']=boundary
   recent=list(bars)[-2:];q=sum(float(x[7]) for x in recent);b=sum(float(x[10]) for x in recent)
   mom=sg*100*(float(bars[-1][4])/float(bars[-3][4])-1)
   if q>0 and p.manager.peak<p.manager.levels[0][0] and roi<=.28 and sg*(2*b/q-1)<=0 and mom<=0:reason='STALL'
  if reason:
   p.state='EXIT_PENDING';p.reason=reason
   self.transition(id,'PAPER_EXIT',receipt);m['eligible']=max(t,receipt)+250
   self.emit('EXIT_PENDING',dict(profile=self.name,id=id,reason=reason,roi=roi,t=t))
 def summary(self):
  return dict(closed=len(self.closed),wins=sum(x['pnl']>0 for x in self.closed),cash=self.book.cash,equity=self.book.equity(),active=len(self.meta),frozen=self.frozen,reject=dict(self.reject),reasons=dict(Counter(x['reason'] for x in self.closed)))
def bootstrap(signals):
 bars={};session=requests.Session();a=time.time()*1000
 r=session.get(BASE+'time',timeout=8);r.raise_for_status();offset=int(r.json()['serverTime']-(a+time.time()*1000)/2)
 cutoff=(int(time.time()*1000)+offset)//60000*60000
 # 24h prior-hour model scores plus 60m warmup, two REST pages.
 for s in SYMBOLS:
  rows=[]
  for lo,hi in ((cutoff-1560*60000,cutoff-750*60000),(cutoff-750*60000,cutoff)):
   r=session.get(BASE+'klines',params=dict(symbol=s,interval='1m',startTime=lo,endTime=hi-1,limit=1000),timeout=12);r.raise_for_status();rows.extend(r.json())
  if len(rows)!=1560 or any(int(x[0])!=cutoff-(1560-i)*60000 for i,x in enumerate(rows)):raise ValueError('bootstrap gap '+s)
  for d in ('LONG','SHORT'):
   items=[]
   for i in range(60,len(rows)):
    t=int(rows[i][0])+60000
    try:z=features(rows[i-60:i+1],d,t)
    except ValueError:z=None
    signals.prepare(s,d,t,z);items.append((t,z))
   signals.score_batch(s,d,items)
  bars[s]=deque(rows[-181:],maxlen=181)
  print('BOOTSTRAP',s,len(rows),flush=True)
 return bars,offset,cutoff
def catchup(signals,bars,cutoff,target):
 if target<cutoff or target-cutoff>15*60000:raise ValueError('catchup outside bound')
 if target==cutoff:return 0
 count=0
 with requests.Session() as session:
  for sym in SYMBOLS:
   r=session.get(BASE+'klines',params=dict(symbol=sym,interval='1m',startTime=cutoff,endTime=target-1,limit=20),timeout=8);r.raise_for_status()
   rows=r.json()
   validate_catchup(rows,cutoff,target)
   for row in rows:
    bars[sym].append(row);t=int(row[0])+60000
    for d in ('LONG','SHORT'):
     try:z=features(list(bars[sym]),d,t)
     except ValueError:z=None
     signals.prepare(sym,d,t,z);signals.score_batch(sym,d,[(t,z)])
    count+=1
 return count
def validate_catchup(rows,cutoff,target):
 if len(rows)!=(target-cutoff)//60000 or any(int(r[0])!=cutoff+i*60000 or int(r[6])!=int(r[0])+59999 for i,r in enumerate(rows)):
  raise ValueError('catchup missing or malformed bar')
def fetch_closed(sym,t):
 # Public REST only. Caller verifies exact closed minute, never an entry trigger.
 r=requests.get(BASE+'klines',params=dict(symbol=sym,interval='1m',startTime=t-60000,endTime=t-1,limit=1),timeout=(2,4));r.raise_for_status()
 rows=r.json();validate_catchup(rows,t-60000,t)
 return rows[0]
def batch_admissible(t,now,sources):
 return len(sources)==len(SYMBOLS) and all(v=='WS' for v in sources.values()) and 0<=now-t<=3000
class MicroObserver:
 def __init__(self):
  self.rows=defaultdict(deque);self.since={};self.seen=set()
 def add(self,s,t,p,q,m,now):
  a=self.rows[s];a.append((t,p,q,m));self.since.setdefault(s,t)
  while a and a[0][0]<now-120000:a.popleft()
  minute=t//60000*60000
  self.seen={k for k in self.seen if k[1]>=minute-60000}
  if self.since[s]>=minute:return []
  out=[]
  for sec in (5,10,15,20,30,36):
   cut=minute+sec*1000;k=(s,minute,sec)
   if k in self.seen or t<cut or not 0<=now-cut<=3000:continue
   self.seen.add(k)
   for d in ('LONG','SHORT'):
    z=micro_inspect(a,minute,sec,d,coverage_verified=True)
    out.append(dict(z,symbol=s,minute=minute,seconds=sec,observed_ms=now,observation_only=True))
  return out
class MarketWatermark:
 """Immutable previous-complete context and same-minute first quorum snapshots.
 No mixed-minute values or REST-derived admission. All decisions remain paper.
 """
 def __init__(self):
  self.rows=defaultdict(dict);self.snap={};self.frozen={}
 def add(self,s,t,z,source,now):
  if s not in SYMBOLS or t%60000 or now<t or source not in ('WS','REST'):raise ValueError('market evidence')
  if s in self.rows[t]:raise ValueError('duplicate market evidence')
  ratio=None
  if z is not None:
   v=z['r5']/max(z['r45'],1e-9)
   if math.isfinite(v) and v>0:ratio=float(v)
  self.rows[t][s]=(ratio,source,now)
  a=self.rows[t]
  # Full previous-minute snapshot is usable only when all valid.
  if len(a)==len(SYMBOLS) and all(v[0] is not None for v in a.values()):
   self.snap[t]=float(np.median([v[0] for v in a.values()]))
  fresh=[v[0] for v in a.values() if v[0] is not None and v[1]=='WS' and 0<=v[2]-t<=3000]
  for n in (6,8):
   if len(fresh)>=n and (t,n) not in self.frozen:
    self.frozen[t,n]=(float(np.median(fresh)),now)
  for k in list(self.rows):
   if k<t-120000:self.rows.pop(k,None);self.snap.pop(k,None)
  for k in list(self.frozen):
   if k[0]<t-120000:self.frozen.pop(k,None)
 def previous(self,t):return self.snap.get(t-60000)
 def quorum(self,t,n,now):
  v=self.frozen.get((t,n))
  return v[0] if v and v[1]<=now and 0<=now-t<=3000 else None

def coin_admissible(t,now,source,market):
 return source=='WS' and 0<=now-t<=3000 and market is not None and math.isfinite(market)

async def run(seconds):
 root=Path('research/results/pilot_live_paper_runs')/(str(int(time.time()*1000))+'_'+uuid.uuid4().hex[:8]);root.mkdir(parents=True)
 journal=PilotJournal(root/'events.jsonl');emit=journal.append
 signals=Signals(ModelPackage());books={n:Portfolio(n,root/(n+'.paper.sqlite'),emit) for n in PROFILES}
 clock=lambda:int(time.time()*1000)
 counts=Counter();last={};pending=defaultdict(dict);sources=defaultdict(dict);fatal=None;started=time.monotonic();micro=MicroObserver();repair_task=None;repair_target=None;repair_started=0;last_batch=None
 streams='/'.join(s.lower()+'@'+k for s in SYMBOLS for k in ('kline_1m','aggTrade'))
 try:
  bars,offset,cutoff=await asyncio.to_thread(bootstrap,signals);clock=lambda:int(time.time()*1000)+offset
  async with websockets.connect('wss://fstream.binance.com/market/stream?streams='+streams,open_timeout=8,close_timeout=2,ping_interval=20,max_size=500000,max_queue=128) as ws:
   # Bootstrap/catchup must never produce historical admissions.
   # Buffer only final bars while catching up; discard pre-ready trade prints.
   queue=asyncio.Queue(maxsize=200)
   async def collect():
    while True:
     e=json.loads(await ws.recv())['data']
     if e.get('e')=='kline' and e['k']['x']:queue.put_nowait((clock(),e))
   task=asyncio.create_task(collect())
   try:
    target=clock()//60000*60000
    counts['catchup_bars']=await asyncio.to_thread(catchup,signals,bars,cutoff,target)
    # REST can cross another minute. Repeat with fixed target until current,
    # and reject if any buffered final-bar overflow or WS reader failure.
    for _ in range(5):
     nxt=clock()//60000*60000
     if nxt==target:break
     counts['catchup_bars']+=await asyncio.to_thread(catchup,signals,bars,target,nxt);target=nxt
    else:raise ValueError('catchup did not converge')
    if task.done():task.result()
   finally:
    task.cancel();await asyncio.gather(task,return_exceptions=True)
   # Avoid skipping any final bar between catchup and reader handoff.
   # If boundary passed, fail closed rather than assume complete history.
   if clock()//60000*60000!=target:raise ValueError('catchup handoff boundary')
   while not queue.empty():
    _,e=queue.get_nowait()
    if int(e['k']['t'])+60000>target:raise ValueError('unprocessed final bar at handoff')
   ready=clock();started=time.monotonic()
   emit('START',dict(symbols=SYMBOLS,profiles=list(PROFILES),order_authorized=False,telegram_ready=False,decision_mode='PREVIOUS_COMPLETE_MINUTE',quorum_observe=[6,8],bootstrap_cutoff=cutoff,ready_ms=ready,catchup_bars=counts['catchup_bars']))
   print('READY',target,'catchup',counts['catchup_bars'],flush=True)
   last_batch=target
   water=MarketWatermark();shadow_pending={}
   for sy in SYMBOLS:
    try:z=features(list(bars[sy]),'LONG',target)
    except ValueError:z=None
    water.add(sy,target,z,'REST',ready)
   async def repair(t,missing):
    async def one(sym):return sym,await asyncio.to_thread(fetch_closed,sym,t)
    return await asyncio.gather(*(one(sym) for sym in missing))
   def shadow_compare(now):
    for (sy,d,t),v in list(shadow_pending.items()):
     for n in (6,8):
      if n in v['done']:continue
      market=water.quorum(t,n,now)
      if market is None:
       if now-t>3000:v['done'].add(n)
       continue
      z=v['z'];f=z['features'];a=v['a']
      q,phase=intensity_quantile(z['r5'],z['r45'],f['volume5'],abs(f['ret5'])/max(z['r45'],1e-9),f['flow5'],market)
      r=signals.package.score(sy,d,z['regime'],f,q,v['prior'])
      eligible=coin_admissible(t,now,v['source'],market)
      emit('QUORUM_SCORE',dict(symbol=sy,direction=d,t=t,quorum=n,phase=phase,quantile=q,armed=a['armed'],ignition=a['ignition'],**r,admission_eligible=eligible,candidate=a['armed'] and r['passed'] and a['ignition'] in IGN,lag_ms=now-t))
      counts[f'quorum{n}_scores']+=1
      if eligible:counts[f'quorum{n}_eligible']+=1
      v['done'].add(n)
     if len(v['done'])==2:del shadow_pending[sy,d,t]
   def accept(sym,row,t,source,now):
    prior=int(bars[sym][-1][0])+60000
    if t<=prior:return
    if t!=prior+60000:raise ValueError(f'bar gap {sym} {prior} {t}')
    validate_catchup([row],t-60000,t)
    bars[sym].append(row);z={}
    for d in ('LONG','SHORT'):
     try:z[d]=features(list(bars[sym]),d,t)
     except ValueError:z[d]=None
    pending[t][sym]=z;sources[t][sym]=source
    counts['closed_bars']+=1
    emit('BAR',dict(symbol=sym,t=t,source=source,lag_ms=now-t))
    water.add(sym,t,z['LONG'],source,now)
    market=water.previous(t)
    eligible=coin_admissible(t,now,source,market)
    counts['coin_eligible' if eligible else 'coin_ineligible']+=1
    candidates=[]
    for d,feature in z.items():
     if feature is not None and feature['regime']:
      hour=t//3600000*3600000
      prior=[v for ts,v in signals.history[sym,d,feature['regime']] if hour-86400000<=ts<hour]
     else:prior=[]
     a=signals.decide(sym,d,t,feature,market if market is not None else float('nan'))
     if a is None:continue
     counts['scores']+=1
     emit('SCORE',dict(a,admission_eligible=eligible,market_asof=t-60000,market_ratio=market,lag_ms=now-t))
     if source=='WS' and 0<=now-t<=3000:
      shadow_pending[sym,d,t]=dict(z=feature,a=a,prior=prior,source=source,done=set())
     if a['candidate']:
      counts['candidates']+=1
      if eligible:candidates.append(a)
      else:counts['suppressed_candidates']+=1
    now=clock()
    for a in sorted(candidates,key=lambda a:(-a['score']/max(a['threshold'],1e-9),a['direction'])):
     if not coin_admissible(t,now,source,market):
      counts['suppressed_candidates']+=1;continue
     # Require fresh observed price stream for this coin.
     if sym not in last or not 0<=now-last[sym][1]<=3000:
      counts['stale_price_candidates']+=1;continue
     for b in books.values():b.admit(a,now)
    shadow_compare(clock())
   def process_batches(now):
    nonlocal last_batch
    t=last_batch+60000
    if len(pending.get(t,{}))!=len(SYMBOLS):return
    batch=pending.pop(t);src=sources.pop(t);last_batch=t
    counts['batches']+=1
    eligible=batch_admissible(t,now,src)
    counts['fresh_batches' if eligible else 'recovered_or_late_batches']+=1
    print('BATCH',t,'v3_eligible',eligible,'sources',dict(Counter(src.values())),flush=True)
   while time.monotonic()-started<seconds:
    try:
     e=json.loads(await asyncio.wait_for(ws.recv(),timeout=.5))['data']
    except asyncio.TimeoutError:e=None
    now=clock()
    if repair_task is not None and repair_task.done():
     for sy,row in repair_task.result():
      accept(sy,row,repair_target,'REST',now)
     counts['repair_batches']+=1;repair_task=None;repair_target=None
    if e is not None:
     s=e.get('s');kind=e.get('e')
     if s in bars:
      counts[kind]+=1
      if kind=='aggTrade':
       aid=int(e['a']);t=int(e['T']);p=float(e['p']);q=float(e['q']);m=e['m']
       if t>=ready:
        if not (math.isfinite(p) and math.isfinite(q) and p>0 and q>0 and type(m)==bool and now-3000<=t<=now+1000):raise ValueError('stale tick '+s)
        if s in last and aid>last[s][0] and (aid!=last[s][0]+1 or t<last[s][1]):raise ValueError('trade gap '+s)
        if s not in last or aid>last[s][0]:
         last[s]=(aid,t)
         for b in books.values():b.trade(s,t,p,q,m,now,bars[s])
         for z in micro.add(s,t,p,q,m,now):
          counts['micro_observations']+=1
          if z['state']=='MICRO_CANDIDATE':
           counts['micro_candidates']+=1;emit('MICRO_OBSERVATION',dict(z,market_ratio=water.previous(z['minute']),context_asof=z['minute']-60000))
      elif kind=='kline' and e['k']['x']:
       k=e['k'];t=int(k['t'])+60000
       if t>now+1000:raise ValueError('future final bar')
       row=[k['t'],k['o'],k['h'],k['l'],k['c'],k['v'],k['T'],k['q'],k['n'],k['V'],k['Q'],0]
       accept(s,row,t,'WS',now)
    process_batches(now)
    shadow_compare(clock())
    target=last_batch+60000
    if now-target>3000 and repair_task is None:
     missing=[sy for sy in SYMBOLS if sy not in pending.get(target,{})]
     if missing:
      print('REPAIR',target,missing,flush=True);counts['repair_requests']+=len(missing)
      repair_target=target;repair_started=now;repair_task=asyncio.create_task(repair(target,missing))
    if repair_task is not None and now-repair_started>9000:raise ValueError('repair deadline')
    if now-target>15000:raise ValueError('unresolved closed bar deadline')
    if not last and now-ready>10000:raise ValueError('no live trades')
    if last and now-max(x[1] for x in last.values())>10000:raise ValueError('market stream stale')
    for b in books.values():
     for id,m in list(b.meta.items()):
      p=b.book.positions[id]
      if p.state in ('OPEN_PENDING','EXIT_PENDING') and now>m['eligible']+6000:raise ValueError('pending fill stale')
      if p.state=='OPEN' and (p.symbol not in last or now-last[p.symbol][1]>5000):raise ValueError('open tick stale')
 except Exception as ex:
  fatal=type(ex).__name__+':'+str(ex);print('FREEZE',fatal,flush=True)
 finally:
  if repair_task is not None:
   repair_task.cancel();await asyncio.gather(repair_task,return_exceptions=True)
  for b in books.values():b.freeze(fatal or 'bounded run ended',clock())
  result=dict(root=str(root),fatal=fatal,counts=dict(counts),profiles={n:b.summary() for n,b in books.items()},order_authorized=False,telegram_ready=False)
  emit('END',result);journal.close()
  (root/'summary.json').write_text(json.dumps(result,indent=2))
  for b in books.values():b.db.close()
  print('RESULT',json.dumps(result),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=90);a=p.parse_args()
 if not 10<=a.seconds<=3600:raise SystemExit('bounded test only')
 asyncio.run(run(a.seconds))
