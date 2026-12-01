"""Bounded independent coin replay, pilot calibration day only."""
import subprocess,sys,json,os,time,shutil
from pathlib import Path
from scanner.pilot_durable_escrow_v1 import SYMBOLS
out=Path('research/results/scalp_m1_payoff_pilot_v1')
status=[]
for s in SYMBOLS:
 if shutil.disk_usage(out).free<2*1024**3:break
 p=out/(s+'.json')
 try:
  if p.exists():
   a=json.loads(p.read_text());assert a['symbol']==s and a['day']=='2026-11-15' and a['order_authorized'] is False
   assert a['expected']==len(a['results'])+a['tail_missing']
   r=dict(symbol=s,rc=0,reused=True,rows=len(a['results']))
  else:
   v=subprocess.run([sys.executable,'-u','research/audit_scalp_m1_payoff_v1.py','--symbol',s],capture_output=True,text=True,timeout=180)
   r=dict(symbol=s,rc=v.returncode,output=v.stdout[-600:],error=v.stderr[-1000:])
 except Exception as e:r=dict(symbol=s,rc=1,error=repr(e))
 status.append(r);q=out/'batch_status.tmp';q.write_text(json.dumps(status,indent=2));q.replace(out/'batch_status.json')
 print(json.dumps(r),flush=True);time.sleep(.5)
