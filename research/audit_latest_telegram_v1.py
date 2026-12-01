import json,subprocess,requests,time,datetime,statistics
from pathlib import Path
MS=60000;tz=datetime.timezone(datetime.timedelta(hours=3))
events=[]
for l in subprocess.check_output(['journalctl','--user','-u','binance1-manual-watch.service','-b','--no-pager','-o','json'],text=True).splitlines():
 try:
  j=json.loads(l);m=json.loads(j['MESSAGE'])
  if (m.get('event')=='EARLY_WATCH_TELEGRAM' and m.get('delivery')=='SENT') or (m.get('event')=='WATCH_PREVIEW' and m.get('telegram_delivery')=='SENT'):
   events.append({'symbol':m['symbol'],'direction':m['direction'],'t':int(j['__REALTIME_TIMESTAMP'])//1000,'type':m['event']})
 except (ValueError,KeyError,TypeError):pass
s=requests.Session();base='https://fapi.binance.com/fapi/v1/'
def get(p,args={}):
 r=s.get(base+p,params=args,timeout=10);r.raise_for_status();return r.json()
now=get('time')['serverTime'];errors=[]
for e in events[-20:]:
 try:
  t=e['t']//MS*MS;sg=1 if e['direction']=='LONG' else -1
  raw=get('klines',{'symbol':e['symbol'],'interval':'1m','startTime':t-105*MS,'endTime':min(now-1,t+16*MS-1),'limit':121})
  b={int(a[0]):a for a in raw if int(a[6])<now}
  # minute boundary reference, next closed bars only
  px=float(b[t][1]);e['ref']=px
  e['prior']={str(h):sg*100*(px/float(b[t-h*MS][1])-1) for h in (1,2,3,4,5,15,30,45) if t-h*MS in b}
  e['forward']={}
  for h in (1,3,5,10,15):
   if all(t+j*MS in b for j in range(h)):
    w=[b[t+j*MS] for j in range(h)];v=[sg*100*(float(a[k])/px-1) for a in w for k in (2,3)]
    e['forward'][str(h)]={'gross':sg*100*(float(w[-1][4])/px-1),'mfe':max(v),'mae':min(v)}
  e['before_detail']=[]
  for lag in range(5,0,-1):
   a=b[t-lag*MS]; q=float(a[7]);flow=sg*(2*float(a[10])/q-1) if q else 0
   hist=[float(b[t-(lag+j)*MS][7]) for j in range(1,31)]
   e['before_detail'].append({'minute':-lag,'ret':sg*100*(float(a[4])/float(a[1])-1),'flow':flow,'volume_ratio':q/max(statistics.median(hist),1e-12)})
  print(datetime.datetime.fromtimestamp(e['t']/1000,tz).strftime('%H:%M:%S'),e['symbol'],e['direction'],'PRIOR',e['prior'],'FWD',e['forward'],'BEFORE',e['before_detail'],flush=True)
  time.sleep(.3)
 except Exception as ex:
  errors.append(str(ex));print('ERROR',ex,flush=True)
  if isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429):break
out={'events':events,'errors':errors,'asof':now,'manual_only':True,'order_authorized':False}
Path('research/results/BINANCE1_LATEST_TELEGRAM_20261125.json').write_text(json.dumps(out,indent=2))
print('DONE',len(events),'ERRORS',errors)
