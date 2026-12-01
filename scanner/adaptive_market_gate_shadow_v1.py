"""Research-only causal gate. Scores are not trade permissions."""
import numpy as np
def intensity_quantile(range5,range45,volume5,extension,flow,market_ratio):
    # Exploratory fixed rules, not fitted to holdout.
    if not all(np.isfinite([range5,range45,volume5,extension,flow,market_ratio])) or range45<=0:return .99,'UNKNOWN'
    ratio=range5/range45
    if extension>=3 or ratio>=2.5 or market_ratio>=2.5:return .995,'EXTREME'
    if ratio>=1.2 and volume5>=1.2 and flow>=.08 and extension<1.8:return .98,'EARLY'
    if ratio<.7 and volume5<.8 and market_ratio<.85:return .995,'CALM'
    if ratio>=1.5 or extension>=1.8:return .992,'EXTENDED'
    return .99,'NORMAL'
def thresholds(train_scores,prior_scores,quantile=.99,min_history=120):
    a=np.asarray(train_scores,dtype=float);b=np.asarray(prior_scores,dtype=float)
    a=a[np.isfinite(a)];b=b[np.isfinite(b)]
    if len(a)<min_history:return None,None
    base=float(np.quantile(a,quantile))
    # Shrink rolling threshold toward fixed coin calibration; cap drift.
    if len(b)<min_history:return base,base
    rolling=float(np.quantile(b,quantile))
    return base,float(np.clip(.5*base+.5*rolling,.75*base,min(1.,1.25*base)))
