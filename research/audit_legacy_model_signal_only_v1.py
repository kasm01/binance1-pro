import gzip,json
from pathlib import Path
import numpy as np
from sklearn.metrics import roc_auc_score
from scanner.legacy_model_signal_only_v1 import LegacyEvidence
r=Path('research/results');x=json.load(gzip.open(r/'BINANCE1_PUBLIC_1M_24H_20261124.json.gz','rt'));a=LegacyEvidence();out=[]
for sym,raw in x['raw'].items():
 for interval in ('1m','3m'):
  try:m,b,p=a.series(sym,interval,raw,x['end'])
  except (FileNotFoundError,ValueError) as e:
   out.append(dict(symbol=sym,interval=interval,state='UNAVAILABLE',reason=str(e)));continue
  h=m['label_horizon'];c=np.array([v[4] for v in b]);ret=c[h:]/c[:-h]-1
  mask=np.array([v[6]+1>=x['start'] for v in b[:-h]])
  y=ret[mask]>m['label_thr'];score=p[:-h][mask];ret=ret[mask]
  result=dict(symbol=sym,interval=interval,state='EVIDENCE_ONLY',n=len(score),auc_up=float(roc_auc_score(y,score)),auc_down_rank=float(roc_auc_score(ret< -m['label_thr'],-score)),mean=float(score.mean()),std=float(score.std()),min=float(score.min()),max=float(score.max()),label_horizon=h,threshold=m['label_thr'])
  print(result,flush=True);out.append(result)
(r/'BINANCE1_LEGACY_MODEL_SIGNAL_ONLY_20261125.json').write_text(json.dumps({'rows':out,'order_authorized':False,'telegram_ready':False},indent=2))
print('AVAILABLE',sum(a['state']=='EVIDENCE_ONLY' for a in out),'TOTAL',len(out))
