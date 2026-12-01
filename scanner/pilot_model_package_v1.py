"""Trusted local research model package; no order authority."""
import hashlib,json,math
from pathlib import Path
import joblib,numpy as np,sklearn
FEATURES=('ret1','ret3','ret5','ret15','ret30','ret45','flow1','flow3','flow5','flow15','flow30','flow45','prep_score','volume5','break_noise','prior5_noise','flow_delta','volume1','noise')
class ModelPackage:
 def __init__(self,path='models/pilot_v1'):
  root=Path(path);m=json.loads((root/'manifest.json').read_text())
  if m['schema']!='pilot.model.v1' or m['order_authorized'] is not False or tuple(m['features'])!=FEATURES or m['sklearn']!=sklearn.__version__:raise ValueError('manifest')
  self.models={};self.cal={}
  for x in m['models']:
   k=(x['direction'],x['regime']);name=f'{k[0]}_{k[1]}.joblib'
   if x['file']!=name or k in self.models:raise ValueError('model identity')
   p=root/name
   if hashlib.sha256(p.read_bytes()).hexdigest()!=x['sha256']:raise ValueError('hash')
   model=joblib.load(p)
   if model.n_features_in_!=len(FEATURES) or list(model.classes_)!=[False,True]:raise ValueError('model contract')
   self.models[k]=model
  if set(self.models)!={(d,r) for d in ('LONG','SHORT') for r in (-1,1)}:raise ValueError('model coverage')
  for x in m['calibration']:
   k=(x['symbol'],x['direction'],x['regime'])
   if k in self.cal or x['n']<120:raise ValueError('calibration')
   base={float(q):float(v) for q,v in x['base'].items()}
   if set(base)!={.965,.98,.99,.992,.995} or not all(math.isfinite(v) and 0<=v<=1 for v in base.values()):raise ValueError('threshold')
   self.cal[k]=base
 def score(self,symbol,direction,regime,features,quantile,history):
  if tuple(features)!=FEATURES:raise ValueError('feature order')
  a=np.array(list(features.values()),dtype=float)
  if not np.isfinite(a).all():raise ValueError('features')
  base=self.cal[symbol,direction,regime][quantile]
  h=np.asarray(history,dtype=float)
  if not np.isfinite(h).all() or np.any((h<0)|(h>1)):raise ValueError('history')
  threshold=float(np.clip(.5*base+.5*np.quantile(h,quantile),.75*base,min(1.,1.25*base))) if len(h)>=120 else base
  score=float(self.models[direction,regime].predict_proba(a.reshape(1,-1))[0,1])
  return dict(score=score,threshold=threshold,passed=score>=threshold,order_authorized=False)
