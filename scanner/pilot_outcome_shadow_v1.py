"""Trade-print proxy outcomes, causal entry after actual observation.
No orders; no claims of executable fills."""
import bisect, math
def measure(candidate, rows, coverage_end_ms, *, delays=(0,10,30,60), horizons=(1,3,5,10,15), cost_pct=.14, max_wait_ms=5000):
    if candidate['direction'] not in ('LONG','SHORT'):raise ValueError('direction')
    ts=candidate['observed_ms'];sg=1 if candidate['direction']=='LONG' else -1
    if any(not math.isfinite(p) or p<=0 for t,p in rows) or any(b[0]<a[0] for a,b in zip(rows,rows[1:])):raise ValueError('invalid trade rows')
    times=[t for t,p in rows];out={}
    for delay in delays:
        target=ts+delay*1000;i=bisect.bisect_left(times,target)
        if i==len(rows) or times[i]-target>max_wait_ms:
            out[str(delay)]={'state':'ENTRY_UNAVAILABLE'};continue
        entry_t,entry=rows[i];results={}
        for h in horizons:
            end=entry_t+h*60000
            if coverage_end_ms<end:results[str(h)]={'state':'PENDING'};continue
            j=bisect.bisect_right(times,end)-1
            if j<i or end-times[j]>max_wait_ms:results[str(h)]={'state':'EXIT_UNAVAILABLE'};continue
            path=[sg*100*(p/entry-1) for _,p in rows[i:j+1]]
            results[str(h)]={'state':'MEASURED','gross_pct':path[-1],'net_pct':path[-1]-cost_pct,'mfe_pct':max(path),'mae_pct':min(path),'exit_t':times[j]}
        out[str(delay)]={'state':'ENTRY_PROXY','entry_t':entry_t,'entry_price':entry,'entry_wait_ms':entry_t-target,'horizons':results}
    return out
