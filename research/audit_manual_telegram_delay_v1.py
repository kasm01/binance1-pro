"""Actual server-confirmed Telegram sends, public trade-price proxies only.
No account endpoints, notifications, or orders. Bounded request budget.
"""
import json,subprocess,statistics,time,requests,datetime
from pathlib import Path
ROOT=Path('research/results'); MS=60000
BASE='https://fapi.binance.com/fapi/v1/'
def main():
    text=subprocess.check_output(['journalctl','--user','-u','binance1-manual-watch.service','--since','2026-11-24 00:00:00','--no-pager','-o','json'],text=True)
    events=[]
    for line in text.splitlines():
        try:
            j=json.loads(line); m=json.loads(j['MESSAGE'])
            if m.get('event')=='EARLY_WATCH_TELEGRAM' and m.get('delivery')=='SENT':
                events.append({'symbol':m['symbol'],'direction':m['direction'],'sent_ms':int(j['__REALTIME_TIMESTAMP'])//1000})
        except (ValueError,TypeError,KeyError):continue
    events.sort(key=lambda e:e['sent_ms'])
    s=requests.Session();calls=0;blocked=False
    def get(path,params=None):
        nonlocal calls,blocked
        if blocked:raise RuntimeError('API budget blocked')
        if calls>=80:raise RuntimeError('local request budget')
        calls+=1
        r=s.get(BASE+path,params=params,timeout=12)
        if r.status_code in (429,418):blocked=True
        r.raise_for_status()
        if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=1200:blocked=True
        time.sleep(.25)
        return r.json()
    asof=int(get('time')['serverTime']); errors=[]
    for e in events:
        t=e['sent_ms'];sym=e['symbol'];sign=1 if e['direction']=='LONG' else -1
        anchor=t//MS*MS
        try:
            raw=get('klines',{'symbol':sym,'interval':'1m','startTime':anchor-46*MS,'endTime':min(asof-1,anchor+17*MS-1),'limit':65})
            bars={int(b[0]):b for b in raw if int(b[6])<asof}
            if anchor not in bars or anchor-MS not in bars:raise ValueError('not yet closed')
            reference=float(bars[anchor][1]);e['reference_minute_open']=reference
            e['send_lag_ms']=t-anchor
            def ret(p):return sign*100*(p/reference-1)
            e['prior']={str(h):sign*100*(reference/float(bars[anchor-h*MS][1])-1) for h in (1,3,5,15,30,45) if anchor-h*MS in bars}
            e['minute_outcomes']={}
            for h in (1,3,5,10,15):
                w=[bars.get(anchor+j*MS) for j in range(h)]
                if any(b is None for b in w):continue
                vals=[ret(float(b[k])) for b in w for k in (2,3)]
                e['minute_outcomes'][str(h)]={'gross':ret(float(w[-1][4])),'mfe':max(vals),'mae':min(vals)}
            # 60s delayed reference: next minute open, horizon measured from delayed entry.
            if anchor+MS in bars:
                px=float(bars[anchor+MS][1]);e['minute_delayed']={}
                for h in (1,3,5,10,15):
                    w=[bars.get(anchor+(j+1)*MS) for j in range(h)]
                    if any(b is None for b in w):continue
                    v=[sign*100*(float(b[k])/px-1) for b in w for k in (2,3)]
                    e['minute_delayed'][str(h)]={'gross':sign*100*(float(w[-1][4])/px-1),'mfe':max(v),'mae':min(v)}
        except Exception as ex:errors.append({'symbol':sym,'sent_ms':t,'stage':'minute','error':str(ex)})
    # Fixed latest 8 matured signals, entry at first trade >= target, within 10s.
    # Exit at first trade >= target+3/5min, within 10s. Only 5m fixed exit from each entry target.
    eligible=[e for e in events if asof-e['sent_ms']>=7*MS and 'reference_minute_open' in e][-8:]
    for e in eligible:
        t=e['sent_ms']; sym=e['symbol'];sign=1 if e['direction']=='LONG' else -1
        e['tick_delays']={}
        def first(target):
            rows=get('aggTrades',{'symbol':sym,'startTime':target,'endTime':target+9999,'limit':1})
            if not rows:return None
            a=rows[0]
            if not target<=int(a['T'])<=target+9999:return None
            return int(a['T']),float(a['p'])
        for delay in (10,30,60):
            try:
                a=first(t+delay*1000)
                b=first(t+delay*1000+300000)
                if a is None or b is None:raise ValueError('no trade in bounded window')
                g=sign*100*(b[1]/a[1]-1)
                e['tick_delays'][str(delay)]={'entry_ms':a[0],'exit_ms':b[0],'entry':a[1],'exit':b[1],'gross5':g,'net5':g-.14}
            except Exception as ex:errors.append({'symbol':sym,'sent_ms':t,'stage':str(delay),'error':str(ex)})
        print('TICK',sym,e['direction'],e['tick_delays'],flush=True)
        if blocked:break
    summary={}
    # Common cohort across minute horizons avoids shifting sample.
    complete=[e for e in events if '15' in e.get('minute_outcomes',{}) and '15' in e.get('minute_delayed',{})]
    for k in ('minute_outcomes','minute_delayed'):
        summary[k]={}
        for h in ('1','3','5','10','15'):
            a=[e[k][h] for e in complete]
            summary[k][h]={'n':len(a),'net':statistics.mean(v['gross']-.14 for v in a) if a else None,'wins':sum(v['gross']>.14 for v in a),'mfe':statistics.mean(v['mfe'] for v in a) if a else None,'mae':statistics.mean(v['mae'] for v in a) if a else None}
    common=[e for e in eligible if all(str(d) in e.get('tick_delays',{}) for d in (10,30,60))]
    summary['ticks']={str(d):{'n':len(common),'net5':statistics.mean(e['tick_delays'][str(d)]['net5'] for e in common) if common else None,'wins':sum(e['tick_delays'][str(d)]['net5']>0 for e in common)} for d in (10,30,60)}
    out={'asof':asof,'calls':calls,'errors':errors,'confirmed_sends':len(events),'events':events,'summary':summary,'manual_only':True,'order_authorized':False,'notes':'Journal send confirmation not phone receipt. Minute-open proxy can precede confirmation by seconds. Tick first-print proxy not executable quote. Fixed 5m exit measured from target not actual print. Latest matured 8 selected before outcomes.'}
    (ROOT/'BINANCE1_MANUAL_TELEGRAM_DELAY_20261125.json').write_text(json.dumps(out,indent=2))
    print('SUMMARY',summary,'CALLS',calls,'ERRORS',errors,flush=True)
    for e in events:
        print('SEND',datetime.datetime.fromtimestamp(e['sent_ms']/1000,datetime.timezone(datetime.timedelta(hours=3))).strftime('%H:%M:%S'),e['symbol'],e['direction'],'prior',e.get('prior',{}).get('3'),'fwd',[(h,round(v['gross'],4)) for h,v in e.get('minute_outcomes',{}).items()],flush=True)
if __name__=='__main__':main()
