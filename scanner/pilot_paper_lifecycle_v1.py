"""Single-process paper lifecycle. No network, exchange client, Redis or live publishing."""
from dataclasses import dataclass
from threading import RLock
from math import isfinite
import json
from orchestration.risk.central_risk_master import CentralRiskConfig,CentralRiskMaster,PortfolioRiskState,PositionExposure,EntryRiskRequest
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
from scanner.pilot_correlation_risk_shadow_v1 import conflict
@dataclass
class Position:
 id:str
 symbol:str
 direction:str
 slot:str
 notional:float
 noise:float
 regime:int
 state:str='RESERVED'
 price:float=0.
 opened_ms:int=0
 last_ms:int=0
 manager:object=None
 reason:str=''
 mark:float=0.
 risk_mode:str='NORMAL'
class PaperBook:
 def __init__(self,equity=2000,profile='config/pilot/integration_v1.json'):
  self.cfg=json.load(open(profile))
  if self.cfg['mode']!='SHADOW_ONLY' or self.cfg['order_authorized'] is not False or self.cfg['production_authorized'] is not False:raise ValueError('paper only')
  if not isfinite(equity) or equity<=0:raise ValueError('equity')
  self.cash=equity;self.riskstate=PortfolioRiskState(equity);self.lock=RLock();self.positions={};self.seen=set()
  # Synthetic test caps only. 10% margin per slot, 80% maximum margin.
  self.risk=CentralRiskMaster(CentralRiskConfig(max_open_positions=8,max_gross_exposure_ratio=1.6,max_long_exposure_ratio=.8,max_short_exposure_ratio=.8,max_abs_net_exposure_ratio=.8,max_symbol_exposure_ratio=.2,production_authorized=False))
 def exposure(self):
  return [PositionExposure(p.slot,p.symbol,p.direction,p.notional*(p.mark/p.price if p.price else 1),p.risk_mode) for p in self.positions.values()]
 def equity(self):
  return self.cash+sum(p.notional*((1 if p.direction=='LONG' else -1)*(p.mark/p.price-1)-.0014) for p in self.positions.values() if p.price)
 def reserve(self,id,symbol,direction,regime,noise,now,observed,matrix=None,indices=None):
  with self.lock:
   if not isinstance(id,str) or not id or id in self.seen:return 'DUPLICATE'
   if symbol not in self.cfg['symbols'] or direction not in ('LONG','SHORT') or regime not in (-1,1) or not isfinite(noise) or noise<=0 or type(now)!=int or type(observed)!=int or not 0<=now-observed<=3000:return 'INVALID'
   if any(p.symbol==symbol for p in self.positions.values()):return 'SYMBOL_BUSY'
   occupied={p.slot for p in self.positions.values()}
   slot=next((f'{direction}_SLOT_{i}' for i in range(1,5) if f'{direction}_SLOT_{i}' not in occupied),None)
   if slot is None:return 'SIDE_CAP'
   eq=self.equity();ex=self.exposure()
   self.riskstate,_=self.risk.update_state_on_mtm(state=self.riskstate,mtm_equity=eq)
   if self.risk.evaluate_exposure_health(portfolio_equity=eq,positions=ex).freeze_new_entries:return 'EXPOSURE'
   if matrix is not None and indices is not None:
    hit=conflict(matrix,indices,dict(symbol=symbol,direction=direction),[dict(symbol=p.symbol,direction=p.direction) for p in self.positions.values()],self.cfg['correlation']['threshold'])
    if hit and self.cfg['correlation']['mode']=='enforce':return 'CORRELATION'
   elif self.cfg['correlation']['mode']=='enforce':return 'CORRELATION_UNKNOWN'
   d=self.risk.evaluate_entry(request=EntryRiskRequest(slot,symbol,direction,eq*.2),state=self.riskstate,portfolio_equity=eq,positions=ex)
   if d.state!='READY' or d.production_ready:return 'RISK_REJECT'
   self.positions[id]=Position(id,symbol,direction,slot,d.allowed_notional,noise,regime,last_ms=now,risk_mode=d.portfolio_mode)
   self.seen.add(id);return 'RESERVED'
 def submit(self,id):
  with self.lock:
   p=self.positions[id]
   if p.state!='RESERVED':raise ValueError('state')
   p.state='OPEN_PENDING'
 def fill_open(self,id,price,t):
  with self.lock:
   p=self.positions[id]
   if p.state!='OPEN_PENDING' or not isfinite(price) or price<=0 or type(t)!=int or t<p.last_ms:raise ValueError('fill')
   p.price=p.mark=price;p.opened_ms=p.last_ms=t;p.state='OPEN'
   p.manager=TickProfit(2,p.noise,True,0,2,300 if p.regime==1 else 900)
 def tick(self,id,price,t):
  with self.lock:
   p=self.positions[id]
   if p.state!='OPEN' or not isfinite(price) or price<=0 or type(t)!=int or t<p.last_ms:raise ValueError('tick')
   p.mark=price;p.last_ms=t
   roi=(1 if p.direction=='LONG' else -1)*200*(price/p.price-1)
   reason=p.manager.update((t-p.opened_ms)/1000,roi)
   if reason:p.state='EXIT_PENDING';p.reason=reason
   return reason
 def fill_close(self,id,price,t):
  with self.lock:
   p=self.positions[id]
   if p.state!='EXIT_PENDING' or not isfinite(price) or price<=0 or type(t)!=int or t<=p.last_ms:raise ValueError('close fill')
   pnl=p.notional*((1 if p.direction=='LONG' else -1)*(price/p.price-1)-.0014)
   self.cash+=pnl;del self.positions[id]
   self.riskstate,_=self.risk.update_state_on_close(state=self.riskstate,equity_after=self.equity(),pnl_net=pnl,opened_risk_mode=p.risk_mode,is_risk_stop=p.reason=='STOP')
   return dict(id=id,state='CLOSED',pnl=pnl,reason=p.reason,order_authorized=False)
