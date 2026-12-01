import json,gzip
from pathlib import Path
import pytest
from scanner.legacy_model_signal_only_v1 import LegacyEvidence,native_bars,MS
def rows(n=93):
    return [[i*MS,10,11,9,10,100,(i+1)*MS-1,1000,20,50,500,0] for i in range(n)]
def test_native_alignment():
    b=native_bars(rows()[1:-1],'3m',92*MS)
    assert b[0][0]==3*MS and b[-1][6]==90*MS-1
    assert b[0][5]==300 and b[0][8]==60
@pytest.mark.parametrize('kind',['gap','future','missing','bad_flow'])
def test_invalid(kind):
    r=rows()
    if kind=='gap':r.pop(5)
    if kind=='missing':r[5].pop()
    if kind=='bad_flow':r[5][10]=2000
    with pytest.raises(ValueError):native_bars(r,'3m',(92 if kind=='future' else 93)*MS)
def test_missing_model_no_fallback(tmp_path):
    a=LegacyEvidence(tmp_path).inspect('BTCUSDT','1m',rows(),93*MS)
    assert a['state']=='UNAVAILABLE' and not a['order_authorized'] and not a['telegram_ready'] and a['short_probability'] is None
def test_real_model_causal_prefix():
    p=Path('research/results/BINANCE1_PUBLIC_1M_24H_20261124.json.gz')
    if not p.exists():pytest.skip('research cache absent')
    x=json.load(gzip.open(p,'rt'));r=x['raw']['AVAXUSDT'];a=LegacyEvidence()
    for interval in ('1m','3m'):
        end=int(r[299][6])+1
        z=a.inspect('AVAXUSDT',interval,r[:300],end)
        m,b,s=a.series('AVAXUSDT',interval,r,x['end'])
        match=[i for i,v in enumerate(b) if int(v[6])+1==z['close_ms']]
        assert z['state']=='MODEL_EVIDENCE_ONLY' and len(match)==1
        assert z['p_up_threshold']==pytest.approx(s[match[0]],abs=1e-10)
