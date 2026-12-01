"""Bounded public market-data pilot. No credentials, Telegram, or orders."""
import asyncio,json,time, argparse,uuid,signal
from scanner.pilot_journal_v1 import PilotJournal
from collections import defaultdict,deque,Counter
from pathlib import Path
import requests,websockets
from scanner.pilot_signal_only_v1 import PilotEngine,PILOT,MS
from scanner.pilot_motion_memory_v1 import MotionMemory,book_features,book_change
from scanner.movement_lifecycle_shadow_v1 import inspect_phase
from scanner.pilot_context_hazard_v1 import market_context,micro_breadth,snapshot,hazard20,hazard30,absorption
ROOT=Path('research/results')
BASE='https://fapi.binance.com/fapi/v1/'
def bootstrap(engine):
    with requests.Session() as s:
        a=time.time()*1000;r=s.get(BASE+'time',timeout=8);r.raise_for_status();b=time.time()*1000
        offset=int(r.json()['serverTime']-(a+b)/2)
        for sym in PILOT:
            r=s.get(BASE+'klines',params={'symbol':sym,'interval':'1m','limit':181},timeout=8);r.raise_for_status()
            if not engine.bus.bootstrap(sym,r.json(),int(time.time()*1000)+offset):raise ValueError('bootstrap '+sym)
            time.sleep(.15)
    return offset
class TradeBuffer:
    def __init__(self):self.rows=deque();self.last=None;self.since=None;self.last_t=None
    def add(self,e,now):
        a,t,p,q,m=int(e['a']),int(e['T']),float(e['p']),float(e['q']),e['m']
        if not (p>0 and q>0 and type(m) is bool and now-5000<=t<=now+1000):raise ValueError('invalid_or_stale_trade')
        if self.last is not None and a<=self.last:return 'duplicate'
        gap=self.last is not None and (a!=self.last+1 or t<self.last_t)
        if gap:self.rows.clear();self.since=None
        if self.since is None:self.since=t
        self.last=a;self.last_t=t;self.rows.append((t,p,q,m))
        while self.rows and self.rows[0][0]<now-120000:self.rows.popleft()
        return 'gap' if gap else 'accepted'
    def covered(self,minute,cutoff):
        # Require post-cutoff print as event-time watermark, no missing IDs,
        # and stream observation preceding minute start.
        return self.since is not None and self.since<minute and self.last_t>=cutoff
async def run(seconds):
    run_id=str(int(time.time()*1000))+'_'+uuid.uuid4().hex[:8]
    journal=PilotJournal(ROOT/'pilot_shadow_runs'/(run_id+'.jsonl'))
    stop=asyncio.Event()
    for sig in (signal.SIGINT,signal.SIGTERM):asyncio.get_running_loop().add_signal_handler(sig,stop.set)
    engine=PilotEngine();offset=await asyncio.to_thread(bootstrap,engine)
    clock=lambda:int(time.time()*1000)+offset
    buffers={s:TradeBuffer() for s in PILOT};book={};depth={};mark={};counts=Counter();per=defaultdict(Counter);evaluated=set();candidates=[]
    started=time.monotonic();errors=deque(maxlen=100);connection_count=0
    candidate_count=0;observation_count=0;fatal=None
    journal.append('START',dict(run_id=run_id,seconds=seconds,symbols=list(PILOT),order_authorized=False,telegram_ready=False))
    memory=MotionMemory();book_trace={s:deque(maxlen=240) for s in PILOT};phase_counts=Counter();observations=[]
    streams='/'.join(s.lower()+'@'+k for s in PILOT for k in ('kline_1m','aggTrade','markPrice@1s'))
    # Binance public orderbook streams may require separate endpoint.
    public='/'.join(s.lower()+'@'+k for s in PILOT for k in ('bookTicker','depth20@500ms'))
    async def market():
        nonlocal connection_count,engine,buffers,memory,candidate_count,observation_count,fatal
        while not stop.is_set() and time.monotonic()-started<seconds:
            try:
                async with websockets.connect('wss://fstream.binance.com/market/stream?streams='+streams,open_timeout=8,close_timeout=2,ping_interval=20,max_size=500000) as ws:
                    connection_count+=1
                    if connection_count>1:
                        engine=PilotEngine();offset2=await asyncio.to_thread(bootstrap,engine)
                        if abs(offset2-offset)>1000:raise ValueError('clock drift')
                        buffers={s:TradeBuffer() for s in PILOT};evaluated.clear();memory=MotionMemory()
                    while not stop.is_set() and time.monotonic()-started<seconds:
                        e=json.loads(await asyncio.wait_for(ws.recv(),timeout=10))['data'];s=e.get('s');kind=e.get('e');now=clock()
                        if s not in buffers:continue
                        counts[kind]+=1;per[s][kind]+=1
                        if kind=='kline':
                            z=engine.bus.update_ws(s,e,now)
                            per[s][z]+=1
                            if z in ('GAP_BLOCKED','NEEDS_BOOTSTRAP','MODEL_RAW_INVALID'):raise ValueError(z)
                        elif kind=='markPriceUpdate':mark[s]=now
                        elif kind=='aggTrade':
                            try:state=buffers[s].add(e,now)
                            except ValueError:
                                buffers[s]=TradeBuffer();per[s]['invalid_trade']+=1;continue
                            per[s][state]+=1
                            m=now//MS*MS
                            for sec in (5,10,15,20,30,36):
                                cut=m+sec*1000;key=(s,m,sec)
                                if key in evaluated or now<cut or now-cut>3000 or not buffers[s].covered(m,cut):continue
                                a=engine.evaluate(s,list(buffers[s].rows),m,sec,coverage_verified=True)
                                if a['state']=='UNVERIFIED':continue
                                evaluated.add(key);per[s]['evaluations']+=1
                                bars=list(engine.bus.watch.data[s]);evidence={}
                                for direction in ('LONG','SHORT'):
                                    phase=inspect_phase(bars,list(buffers[s].rows),m,sec,direction,True)
                                    mem=memory.observe(s,direction,m,phase)
                                    phase_counts[phase['state']]+=1
                                    evidence[direction]=dict(phase=phase,memory=mem,book_change=book_change(book_trace[s],cut,now,direction),market=market_context(engine.bus.watch.data_as_lists if hasattr(engine.bus.watch,'data_as_lists') else {k:list(v) for k,v in engine.bus.watch.data.items() if k not in engine.bus.watch.rejections},s,direction,m,PILOT),breadth=micro_breadth(buffers,s,direction,m,sec,now))
                                    if sec>=20:
                                        snaps=[snapshot(buffers[s].rows,m,k,direction,True) for k in (5,20)]
                                        prev=bars[-1];opp=(prev['c']<prev['o']) if direction=='LONG' else (prev['c']>prev['o'])
                                        h=hazard20(*snaps,opp);evidence[direction]['hazard20']=h
                                        if sec>=30:
                                            z=snapshot(buffers[s].rows,m,30,direction,True);evidence[direction]['hazard30']=hazard30(h,snaps[1],z);evidence[direction]['absorption']=absorption(snaps[1],z)
                                journal.append('OBSERVATION',dict(symbol=s,t=cut,observed_ms=now,evidence=evidence));observation_count+=1
                                if a['state']=='RESEARCH_CANDIDATE':
                                    d=a['direction'];v=a['sides'][d]['micro'];rec=dict(symbol=s,direction=d,t=cut,observed_ms=now,decision=a['decision'],micro=v,evidence=evidence[d],book=book.get(s),depth=depth.get(s),order_authorized=False,telegram_ready=False)
                                    journal.append('CANDIDATE',rec);candidate_count+=1;print('CANDIDATE',s,d,sec,a['decision']['state'],flush=True)
                            if len(evaluated)>2000:evaluated.intersection_update({x for x in evaluated if x[1]>=m-MS})
            except OSError as ex:
                if 'pilot disk floor' in str(ex) or 'pilot journal cap' in str(ex) or getattr(ex,'errno',None) in (28,5):
                    fatal=str(ex);stop.set();return
                errors.append('market:'+str(ex)[:100]);await asyncio.sleep(2)
            except Exception as ex:
                errors.append('market:'+type(ex).__name__+':'+str(ex)[:100]);print(errors[-1],flush=True)
                await asyncio.sleep(2)
    async def quotes():
        while not stop.is_set() and time.monotonic()-started<seconds:
            try:
                async with websockets.connect('wss://fstream.binance.com/public/stream?streams='+public,open_timeout=8,close_timeout=2,ping_interval=20,max_size=500000) as ws:
                    while not stop.is_set() and time.monotonic()-started<seconds:
                        e=json.loads(await asyncio.wait_for(ws.recv(),timeout=10))['data'];s=e.get('s');kind=e.get('e')
                        if s not in PILOT:continue
                        counts[kind]+=1;per[s][kind]+=1
                        if kind=='bookTicker':
                            b,a=float(e['b']),float(e['a'])
                            if 0<b<=a:book[s]=dict(t=clock(),spread_bps=10000*(a-b)/((a+b)/2))
                        elif kind=='depthUpdate':
                            b,a=e['b'],e['a']
                            f=book_features(b,a,e.get('T',e.get('E')),clock())
                            if f:book_trace[s].append(f)
                            if b and a:
                                mid=(float(b[0][0])+float(a[0][0]))/2
                                depth[s]=dict(t=clock(),depth10=min(sum(float(p)*float(q) for p,q in b if float(p)>=mid*.999),sum(float(p)*float(q) for p,q in a if float(p)<=mid*1.001)))
            except Exception as ex:
                [q.clear() for q in book_trace.values()];book.clear();depth.clear()
                errors.append('quotes:'+type(ex).__name__+':'+str(ex)[:100]);print(errors[-1],flush=True);await asyncio.sleep(2)
    print('BOOTSTRAP',engine.bus.watch.stats(),'clock_offset',offset,flush=True)
    tasks=[asyncio.create_task(market()),asyncio.create_task(quotes())]
    try:
        try:await asyncio.wait_for(stop.wait(),timeout=seconds)
        except asyncio.TimeoutError:pass
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        result=dict(run_id=run_id,journal=str(journal.path),fatal=fatal,phase_counts=dict(phase_counts),observation_count=observation_count,candidate_count=candidate_count,duration=round(time.monotonic()-started,2),counts=dict(counts),per_symbol={s:dict(per[s]) for s in PILOT},cache=engine.bus.watch.stats(),errors=list(errors),market_connections=connection_count,book_symbols=len(book),depth_symbols=len(depth),mark_symbols=len(mark),order_authorized=False,telegram_ready=False)
        try:journal.append('END',result)
        finally:journal.close()
        (ROOT/'pilot_shadow_runs'/(run_id+'.summary.json')).write_text(json.dumps(result,indent=2))
        print('RESULT',json.dumps({k:v for k,v in result.items() if k not in ('candidates','observations')}),'candidates',candidate_count,flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=95);a=p.parse_args()
 if not 10<=a.seconds<=3600:raise SystemExit('bounded 10-3600s only')
 asyncio.run(run(a.seconds))
