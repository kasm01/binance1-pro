"""Research-only episode / extension evidence. No routing or exchange access."""
from math import isfinite
class IgnitionHazard:
    def __init__(self):
        self.episodes={};self.clock={}
    def observe(self,symbol,candidate,lookback):
        out=dict(state='UNVERIFIED',order_authorized=False,telegram_ready=False)
        t=candidate.get('close_ms');d=candidate.get('direction')
        if candidate.get('state')!='MICRO_CANDIDATE' or type(t) is not int or d not in ('LONG','SHORT') or lookback.get('state')!='LOOKBACK_EVIDENCE':return out
        # Only the completed-minute context immediately preceding this snapshot.
        if lookback.get('close_ms')!=t//60000*60000:return out
        if t<=self.clock.get(symbol,-1):return out
        try:
            ext=float(lookback['extension5_noise']);r3=float(lookback['recent3']['ret']);r1=float(lookback['last1']['ret'])
            ret=float(candidate['ret_pct']);flow=float(candidate['flow']);noise=float(lookback['prior_noise_pct']);px=float(candidate['price'])
            if not all(map(isfinite,(ext,r3,r1,ret,flow,noise,px))) or noise<=0 or px<=0:return out
        except (KeyError,TypeError,ValueError):return out
        self.clock[symbol]=t
        prev=self.episodes.get(symbol)
        # A candidate rejected for extension does not change active direction.
        if ext>3:
            return dict(out,state='EXTENSION_CAUTION',reason='prior_5m_over_3_median_1m_ranges',extension=ext)
        if prev is None:
            self.episodes[symbol]=(t,d,px)
            return dict(out,state='ORIGIN_UNVERIFIED',reason='first_observation')
        age=t-prev[0]
        if age>=900000:
            self.episodes[symbol]=(t,d,px)
            return dict(out,state='ORIGIN_UNVERIFIED',reason='episode_expired')
        if d==prev[1]:
            # Re-arm only after recent pullback; no fixed 3m silence requirement.
            if r3<=-noise and r1<=0 and age>=60000:
                self.episodes[symbol]=(t,d,px)
                return dict(out,state='REIGNITION_SHADOW',reason='pullback_then_micro_response')
            return dict(out,state='REPEAT_CAUTION',reason='same_direction_episode')
        # Opposite micro impulse is evidence, not automatic proof of reversal.
        if r3<0 and flow>=.35 and ret>=max(.10,.5*noise):
            self.episodes[symbol]=(t,d,px)
            return dict(out,state='REVERSAL_SHADOW',reason='opposing_recent_move_and_micro_response')
        return dict(out,state='REVERSAL_PENDING',reason='opposite_impulse_unconfirmed')
