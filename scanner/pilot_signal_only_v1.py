"""Fixed ten-symbol, shared-cache, dual-direction research engine.
No exchange client, order, Telegram, or execution authority."""
from scanner.model_bar_bridge_v1 import ModelBarBridge
from scanner.legacy_model_signal_only_v1 import LegacyEvidence
from scanner.movement_lookback_v1 import inspect_lookback
from scanner.micro_sniper_signal_shadow_v1 import inspect
from scanner.ignition_hazard_shadow_v2 import IgnitionHazard
from scanner.taker_flow_quality_shadow_v1 import assess_flow
from core.contra_trend_guard import assess_1m
MS=60000
PILOT=('PIEVERSEUSDT','ARIAUSDT','ELSAUSDT','PROMUSDT','VVVUSDT','INJUSDT','PHAROSUSDT','AKEUSDT','QNTUSDT','CAPUSDT')
class PilotEngine:
    def __init__(self):
        self.bus=ModelBarBridge(list(PILOT))
        self.models=LegacyEvidence()
        self.hazard=IgnitionHazard()
        self.last_candidate={}
        self.evidence_cache={}
    def evaluate(self,symbol,trades,minute_ms,seconds,*,coverage_verified=False):
        base=dict(symbol=symbol,state='UNVERIFIED',order_authorized=False,telegram_ready=False,manual_only=True)
        if symbol not in PILOT or type(minute_ms) is not int or minute_ms%MS or seconds not in (5,10,15,20,30,36):return base
        try:raw,bars=self.bus.snapshot(symbol)
        except ValueError:return dict(base,reason='invalid_shared_cache')
        if len(bars)<90 or bars[-1]['t']+MS!=minute_ms:return dict(base,reason='missing_asof_history')
        key=(symbol,minute_ms)
        if key not in self.evidence_cache:
            m={}
            for interval in ('1m','3m'):
                try:m[interval]=self.models.inspect(symbol,interval,raw,minute_ms)
                except Exception as e:m[interval]=dict(state='UNAVAILABLE',reason=type(e).__name__,order_authorized=False)
            self.evidence_cache={k:v for k,v in self.evidence_cache.items() if k[0]!=symbol}
            self.evidence_cache[key]=m
        model=self.evidence_cache[key]
        contra=assess_1m(raw,minute_ms)
        sides={}
        for d in ('LONG','SHORT'):
            z=inspect_lookback(bars,minute_ms,d);z['close_ms']=minute_ms
            c=inspect(trades,minute_ms,seconds,d,coverage_verified=coverage_verified)
            sides[d]=dict(lookback=z,micro=c,flow=assess_flow(bars,d,observed_at_ms=minute_ms),legacy_long_contra=contra if d=='LONG' else None,model=model)
        winners=[d for d in sides if sides[d]['micro']['state']=='MICRO_CANDIDATE']
        if len(winners)!=1:return dict(base,state='NO_UNIQUE_CANDIDATE',sides=sides)
        d=winners[0];c=sides[d]['micro']
        if self.last_candidate.get(symbol,-1)>=minute_ms:return dict(base,state='MINUTE_ALREADY_OBSERVED',sides=sides)
        self.last_candidate[symbol]=minute_ms
        decision=self.hazard.observe(symbol,c,sides[d]['lookback'])
        return dict(base,state='RESEARCH_CANDIDATE',direction=d,decision=decision,sides=sides)
