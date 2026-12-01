"""Causal rolling signed exposure check. No order authority."""
import numpy as np
def correlation(returns,index,windows=(288,864,2016)):
 # index is exclusive; caller supplies aligned completed 5m returns.
 mats=[]
 for n in windows:
  if index<n:continue
  a=returns[:,index-n:index]
  if not np.isfinite(a).all() or np.any(np.std(a,axis=1)==0):continue
  mats.append(np.corrcoef(a))
 return np.median(mats,axis=0) if len(mats)==len(windows) else None
def conflict(matrix,indices,candidate,active,threshold=.65):
 if matrix is None:return None
 i=indices[candidate['symbol']]
 return any((1 if candidate['direction']==a['direction'] else -1)*matrix[i,indices[a['symbol']]]>=threshold for a in active)
