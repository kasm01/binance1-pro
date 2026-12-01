"""Offline, read-only SGD evidence. No broker, network, Telegram or training."""
from pathlib import Path
import json,re,math
import numpy as np
import pandas as pd
from joblib import load
from features.pipeline import make_matrix,RAW_KLINE_COLS_12,FEATURE_SCHEMA_20
MS=60000
def native_bars(rows,interval,asof_ms):
    if interval not in ('1m','3m'):raise ValueError('unsupported interval')
    n=int(interval[0]); w=n*MS; out=[]; prev=None; group=[]
    for row in rows:
        if len(row)!=12:raise ValueError('missing raw fields')
        a=[float(v) for v in row];t=int(a[0])
        if not all(map(math.isfinite,a)) or a[0]!=t or t%MS or a[6]!=t+MS-1 or t+MS>asof_ms:raise ValueError('invalid or unclosed bar')
        if prev is not None and t!=prev+MS:raise ValueError('source gap')
        prev=t
        if min(a[1:5])<=0 or a[3]>min(a[1],a[4]) or a[2]<max(a[1],a[4]) or min(a[i] for i in (5,7,8,9,10))<0 or a[8]%1 or a[9]>a[5]+1e-7 or a[10]>a[7]+1e-7:raise ValueError('invalid market fields')
        if t%w==0:group=[]
        if group or t%w==0:group.append(a)
        if len(group)==n:
            g=group;out.append([g[0][0],g[0][1],max(x[2] for x in g),min(x[3] for x in g),g[-1][4],sum(x[5] for x in g),g[-1][6],sum(x[7] for x in g),sum(x[8] for x in g),sum(x[9] for x in g),sum(x[10] for x in g),g[-1][11]]);group=[]
    return out
class LegacyEvidence:
    def __init__(self,root='models'):self.root=Path(root);self.cache={}
    def load_exact(self,symbol,interval):
        if not re.fullmatch(r'[A-Z0-9]+USDT',symbol) or interval not in ('1m','3m'):raise ValueError('invalid model identity')
        key=symbol,interval
        if key not in self.cache:
            m=json.loads((self.root/f'model_meta_{symbol}_{interval}.json').read_text())
            if m['symbol']!=symbol or m['interval']!=interval or m['feature_schema']!=FEATURE_SCHEMA_20 or m['feature_source']!='offline_train_hybrid::features.pipeline.make_matrix' or m.get('use_lstm_hybrid') or m.get('best_side')!='long':raise ValueError('unsupported model contract')
            model=load(self.root/f'online_model_{symbol}_{interval}_best.joblib')
            if list(model.classes_)!=[0,1] or model.n_features_in_!=20:raise ValueError('model shape mismatch')
            self.cache[key]=m,model
        return self.cache[key]
    def series(self,symbol,interval,rows,asof_ms):
        m,model=self.load_exact(symbol,interval)
        bars=native_bars(rows,interval,asof_ms)
        if len(bars)<30:raise ValueError('insufficient complete bars')
        X=make_matrix(pd.DataFrame(bars,columns=RAW_KLINE_COLS_12),schema=m['feature_schema'])
        p=model.predict_proba(X[29:])[:,1]
        if not np.isfinite(p).all() or np.any((p<0)|(p>1)):raise ValueError('invalid score')
        return m,bars[29:],p
    def inspect(self,symbol,interval,rows,asof_ms):
        out={'symbol':symbol,'interval':interval,'order_authorized':False,'telegram_ready':False,'short_probability':None}
        try:
            m,b,p=self.series(symbol,interval,rows,asof_ms)
            if asof_ms-int(b[-1][6])-1>=int(interval[0])*MS:raise ValueError('stale native bar')
            out.update(state='MODEL_EVIDENCE_ONLY',p_up_threshold=float(p[-1]),label_horizon=m['label_horizon'],label_thr=m['label_thr'],close_ms=int(b[-1][6])+1)
        except (ValueError,KeyError,FileNotFoundError) as e:out.update(state='UNAVAILABLE',reason=str(e))
        return out
