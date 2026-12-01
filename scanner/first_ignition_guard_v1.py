"""Causal shadow episode guard, not an execution or Telegram policy."""
import math
class FirstIgnition:
    def __init__(self,quiet_ms=180000):
        self.quiet_ms=quiet_ms;self.last={};self.clock={}
    def observe(self,symbol,candidate):
        out={'state':'UNVERIFIED','order_authorized':False,'telegram_ready':False}
        t=candidate.get('close_ms');d=candidate.get('direction')
        if candidate.get('state')!='MICRO_CANDIDATE' or type(t) is not int or d not in ('LONG','SHORT'):return out
        if t<=self.clock.get(symbol,-1):return dict(out,reason='duplicate_or_out_of_order')
        self.clock[symbol]=t
        prior=self.last.get(symbol)
        self.last[symbol]=(t,d)
        if prior is None:return dict(out,state='WARMUP',reason='unknown_episode_origin')
        if t-prior[0]>=self.quiet_ms:return dict(out,state='FIRST_IGNITION',reason='quiet_interval_elapsed')
        if d!=prior[1]:return dict(out,state='REVERSAL_PENDING',reason='opposite_candidate_during_episode')
        return dict(out,state='REPEAT_SUPPRESSED',reason='same_episode')
