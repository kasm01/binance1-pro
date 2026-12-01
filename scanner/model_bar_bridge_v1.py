"""Full raw closed-bar bridge for isolated model research; no I/O."""
from scanner.closed_bar_bus_v1 import ClosedBarBus
from scanner.legacy_model_signal_only_v1 import native_bars,MS
from collections import deque

class ModelBarBridge:
    def __init__(self,symbols,capacity=180):
        self.watch=ClosedBarBus(symbols,capacity)
        self.raw={s:deque(maxlen=capacity) for s in symbols}
    def bootstrap(self,symbol,rows,asof_ms):
        q=self.raw[symbol];q.clear()
        try:
            closed=[r for r in rows if int(r[6])<asof_ms]
            native_bars(closed,'1m',asof_ms)
            if not self.watch.bootstrap(symbol,rows,asof_ms=asof_ms):return False
            q.extend(tuple(r) for r in closed)
            return True
        except (ValueError,TypeError,KeyError,IndexError):
            self.watch.data[symbol].clear()
            self.watch.rejections[symbol]='MODEL_RAW_INVALID'
            return False
    def update_ws(self,symbol,event,asof_ms):
        if symbol not in self.raw:return 'OUTSIDE_UNIVERSE'
        k=event.get('k',{}) if isinstance(event,dict) else {}
        if k.get('x') is not True:return self.watch.update_ws(symbol,event,observed_at_ms=asof_ms)
        try:
            row=tuple(k[n] for n in ('t','o','h','l','c','v','T','q','n','V','Q','B'))
            native_bars([row],'1m',asof_ms)
        except (ValueError,KeyError,TypeError,IndexError):
            self.raw[symbol].clear();self.watch.data[symbol].clear()
            self.watch.rejections[symbol]='MODEL_RAW_INVALID'
            return 'MODEL_RAW_INVALID'
        state=self.watch.update_ws(symbol,event,observed_at_ms=asof_ms)
        if state=='CLOSED_ACCEPTED':self.raw[symbol].append(row)
        elif state in ('GAP_BLOCKED','NEEDS_BOOTSTRAP'):self.raw[symbol].clear()
        return state
    def snapshot(self,symbol):
        raw=list(self.raw[symbol]);watch=list(self.watch.data[symbol])
        if symbol in self.watch.rejections or len(raw)!=len(watch) or any(int(a[0])!=b['t'] for a,b in zip(raw,watch)):
            raise ValueError('unaligned model/watch snapshot')
        return raw,watch
