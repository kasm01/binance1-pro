"""Bounded pilot sample, preselected dates across chronological splits."""
import subprocess,sys,json,time
from pathlib import Path
from scanner.pilot_durable_escrow_v1 import SYMBOLS
out=Path('research/results/scalp_archive_dataset_v2')
results=[]
for day in ('2026-11-03','2026-11-15','2026-11-21'):
 for s in SYMBOLS:
  p=out/f'{s}-{day}.jsonl.meta.json'
  try:
   r=subprocess.run([sys.executable,'-u','research/build_scalp_archive_dataset_v2.py','--symbol',s,'--day',day],capture_output=True,text=True,timeout=180)
   results.append(dict(symbol=s,day=day,rc=r.returncode,output=r.stdout[-2000:],error=r.stderr[-1000:]))
  except subprocess.TimeoutExpired:results.append(dict(symbol=s,day=day,rc=124))
  print(json.dumps(results[-1]),flush=True)
  (out/'pilot_batch_status.json').write_text(json.dumps(results,indent=2))
  time.sleep(.5)
