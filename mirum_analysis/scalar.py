"""Clock, scalar and intervention diagnostics. Input is strictly ordered tick data."""
import math
import numpy as np

PREFERRED = ('pulse_spikes','connectome_entropy','complexity_cycles','firing_var','active_synapses',
             'vt_entropy','sie_gate','sie_v2_reward_mean','td_signal','active_edges','b1_z','gate',
             'vt_coverage','sie_v2_valence_01','avg_weight')
TIMES = ('ts','wall_time_s','run_elapsed_s','exo_time_s')


def packet(metrics,tables,warnings=()):
    return dict(metrics=metrics,tables=tables,warnings=list(warnings))


def columns(rows):
    return sorted({k for r in rows for k in r} - {'tick'})


def stats(values):
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {}
    q = np.percentile(a,[0,5,50,95,100])
    return dict(mean=float(a.mean()),sd=float(a.std()),low=float(q[0]),p05=float(q[1]),
                median=float(q[2]),p95=float(q[3]),high=float(q[4]))


def telemetry(rec):
    rows = rec.rows
    fields = columns(rows)
    warnings = list(rec.warnings)
    gaps = [{'after':a['tick'], 'before':b['tick'], 'missing':b['tick']-a['tick']-1}
            for a,b in zip(rows,rows[1:]) if b['tick']-a['tick']>1]
    summary = []
    for k in fields:
        v = [r[k] for r in rows if k in r]
        summary.append(dict(signal=k,n=len(v),missing=len(rows)-len(v),**stats(v)))
    if rec.clock in ('tick_idx','index','row'):
        warnings.append('Axis is a row index. Lags count records and may span repeated physical ticks.')
    metrics = dict(ticks=len(rows),first_tick=rows[0]['tick'],last_tick=rows[-1]['tick'],
                   axis=rec.clock,missing_ticks=sum(i['missing'] for i in gaps),signals=len(fields),
                   sessions=len(set(r['first_tick'] for r in rec.segments)))
    return packet(metrics,dict(summary=summary,segments=rec.segments,gaps=gaps,ticks=rows),warnings)


def derive(rows):
    """Match derive_h.py when supported. Retain explicit missing terms."""
    output, warnings = [], []
    discrepancies = checks = 0
    for r in rows:
        d={'tick':r['tick']}
        b=r.get('b1_value',r.get('complexity_cycles'))
        if 'avg_weight' in r and r.get('active_synapses',0)>0:
            h = r['avg_weight']*r['active_synapses']
            d['H']=h
            if b is not None:
                d['H_topo']=h+0.01*b
            if 'connectome_entropy' in r:
                d['F']=h-r['connectome_entropy']
        for out,keys in {'S':['connectome_entropy'],'vt_S':['vt_entropy'],'b1':['b1_value','complexity_cycles'],
                         'sie_reward':['sie_v2_reward_mean','sie_total_reward'],
                         'sie_valence':['sie_v2_valence_01'],'omega':['omega_mean'],'a':['a_mean']}.items():
            for key in keys:
                if key in r:
                    d[out]=r[key]
                    break
        if 'omega' in d and 'a' in d:
            d['diss_frac']=abs(d['omega'])/(abs(d['omega'])+abs(d['a'])+1e-30)
        if {'sie_gate','sie_runtime_valence_01','sie_v2_cached_valence_01'}<=r.keys():
            d['gate_expected']=min(1,max(0,r['sie_runtime_valence_01'],r['sie_v2_cached_valence_01']))
            d['gate_error']=r['sie_gate']-d['gate_expected']
            checks+=1
            discrepancies+=int(abs(d['gate_error'])>1e-7)
        output.append(d)
    hn=sum('H' in x for x in output)
    if hn<len(rows):
        warnings.append(f'{len(rows)-hn} rows lack a supported H. Requires avg_weight and positive active_synapses.')
    if not checks:
        warnings.append('The gate identity requires both runtime valence and cached SIE v2 valence.')
    if discrepancies:
        warnings.append(f'{discrepancies} gate values differ from the clamped maximum by more than 1e-7.')
    return packet(dict(H_rows=hn,gate_checks=checks,gate_mismatches=discrepancies if checks else None),
                  {'derived':output},warnings)


def clock(rec):
    boundaries = {s['first_tick'] for s in rec.segments}
    rows, intervals = rec.rows, []
    excluded = {'session_boundary':0,'gap':0,'clock_missing':0,'nonpositive':0}
    for a,b in zip(rows,rows[1:]):
        if b['tick'] in boundaries:
            excluded['session_boundary']+=1
        elif b['tick'] != a['tick']+1:
            excluded['gap']+=1
        else:
            key=next((k for k in TIMES if k in a and k in b),None)
            if not key:
                excluded['clock_missing']+=1
                continue
            dt=b[key]-a[key]
            if dt<=0:
                excluded['nonpositive']+=1
                continue
            intervals.append(dict(tick=b['tick'],clock=key,seconds=dt))
    c=[]
    lookup={i['tick']:i['seconds'] for i in intervals}
    for k in PREFERRED:
        pair=[(r[k],lookup[r['tick']]) for r in rows if k in r and r['tick'] in lookup]
        if len(pair)>=3:
            a,b=np.asarray(pair).T
            if np.ptp(a) and np.ptp(b):
                c.append(dict(signal=k,n=len(a),pearson=float(np.corrcoef(a,b)[0,1])))
    metrics = dict(intervals=len(intervals), **excluded, **{'seconds_'+k:v for k,v in
                   stats([i['seconds'] for i in intervals]).items()})
    tables = dict(intervals=intervals, associations=c)
    warnings = ['No usable adjacent wall-clock intervals.'] if not intervals else []
    # Keep raw wall time, active runtime, native work phase and the selected
    # coordinate separate. An interval needs two consecutive observations.
    keys = ('wall_s', 'active_s', 'work_phase', 'tick_s', 'clock_value')
    if any(all(k in r for k in keys) for r in rows):
        samples = []
        for i, r in enumerate(rows):
            if not all(k in r for k in keys):
                continue
            sample = {k: r[k] for k in ('tick', *keys)}
            if 'update_s' in r:
                sample['update_s'] = r['update_s']
            a = rows[i-1] if i else None
            if (a and r['tick'] not in boundaries and r['tick'] == a['tick']+1
                    and all(k in a for k in keys)):
                for key in ('wall_s', 'active_s', 'work_phase', 'clock_value'):
                    sample['delta_'+key] = r[key]-a[key]
                sample['wall_minus_active_s'] = sample['delta_wall_s']-sample['delta_active_s']
            samples.append(sample)
        metrics.update(clock_samples=len(samples),
                       clock_gaps=len(rows)-len(samples),
                       observed_tick_s=sum(x['tick_s'] for x in samples),
                       mean_tick_ms=1000*sum(x['tick_s'] for x in samples)/len(samples),
                       wall_minus_active_s=sum(x.get('wall_minus_active_s', 0.) for x in samples))
        if all('update_s' in x for x in samples):
            metrics['mean_update_ms'] = 1000*sum(x['update_s'] for x in samples)/len(samples)
        tables['clock_samples'] = samples
        if metrics['clock_gaps']:
            warnings.append('Some ticks lack a complete set of candidate clocks.')
        if any(x['tick_s'] < 0 or any(x.get('delta_'+k, 0.) < 0 for k in
                                      ('active_s','wall_s','work_phase')) for x in samples):
            warnings.append('Observed a negative clock increment. Inspect the raw candidate clock samples.')
    return packet(metrics,tables,warnings)


def exposure(r):
    """Report absent evidence as unknown. Preserve recorded flags separately."""
    counts = [r[k] for k in ('ute_in_count','ute_text_count') if k in r]
    if counts:
        if any(x<0 for x in counts):
            return None
        return int(any(x>0 for x in counts))
    if r.get('has_input') in (0,1):
        return int(r['has_input'])
    return None


def response(rows, *, seed=0, signals=None, width=8):
    if width<1:
        raise ValueError('Response width must be positive')
    flags, episodes, warnings = [], [], []
    prev = None
    disagree = 0
    current = None
    since = 0
    for r in rows:
        t,flag=r['tick'],exposure(r)
        if flag is None or prev!=t-1:
            current=None
        if flag==1:
            if current is None:
                current=len(episodes)
                episodes.append({'episode':current,'start':t,'through':t,'last_input':t,'positive_ticks':0})
            episodes[-1]['positive_ticks']+=1
            episodes[-1]['last_input']=t
            since=0
        elif flag==0 and current is not None:
            since+=1
            if since>2:
                current=None
        if current is not None:
            episodes[-1]['through']=t
        prev=t
        conflict=flag is not None and 'has_input' in r and flag!=r['has_input']
        disagree+=int(conflict)
        flags.append(dict(tick=t,ute_activity=flag,recorded_flag=r.get('has_input'),episode=current,
                          conflict=int(conflict)))
    lookup={r['tick']:r for r in rows}
    by_tick={i['tick']:i['ute_activity'] for i in flags}
    # Eligibility is determined before looking at response signals.
    def quiet(t):
        return all(by_tick.get(i)==0 for i in range(t-width,t))
    def full(t):
        return all(by_tick.get(i) is not None for i in range(t,t+width))
    starts=[e['start'] for e in episodes if quiet(e['start']) and full(e['start'])]
    quiet_times=[t for t in by_tick if quiet(t) and quiet(t+width)]
    # Nearest-in-time non-overlapping references, matched without replacement.
    allowed=set(quiet_times)
    def exclude(t):
        allowed.difference_update(range(t-2*width+1,t+2*width))
    for t in starts:
        exclude(t)
    paired=[]
    import bisect
    for t in starts:
        idx=bisect.bisect_left(quiet_times,t)
        lo,hi=idx-1,idx
        while allowed and (lo>=0 or hi<len(quiet_times)):
            if lo>=0 and (hi>=len(quiet_times) or t-quiet_times[lo]<=quiet_times[hi]-t):
                u=quiet_times[lo]
                lo-=1
            else:
                u=quiet_times[hi]
                hi+=1
            if u in allowed:
                paired.append((t,u))
                exclude(u)
                break
    def delta(k,t):
        vals=[lookup[i].get(k) for i in range(t-width,t+width)]
        if None not in vals:
            return (sum(vals[width:])-sum(vals[:width]))/width
    pairs, effects = [], []
    available=columns(rows)
    for k in (signals or PREFERRED):
        if k not in available:
            continue
        ds=[]
        for t,u in paired:
            a,b=delta(k,t),delta(k,u)
            if a is None or b is None:
                continue
            pairs.append(dict(signal=k,onset=t,quiet=u,onset_delta=a,quiet_delta=b,contrast=a-b))
            ds.append(a-b)
        if ds:
            effects.append(dict(signal=k,pairs=len(ds),**stats(ds)))
    if not paired:
        warnings.append('No eligible onset and quiet pairs. A missing contrast is undefined.')
    if disagree:
        warnings.append('Recorded has_input differs from count-derived UTE activity. Both are retained.')
    warnings.append('UTE activity can include self-generated or other receptor input. Onset contrasts are descriptive.')
    return packet(dict(known_ticks=sum(x is not None for x in by_tick.values()),
                       positive_ticks=sum(x==1 for x in by_tick.values()),flag_disagreements=disagree,
                       episodes=len(episodes),width=width,eligible_onsets=len(starts),paired=len(paired)),
                  dict(activity=flags,episodes=episodes,pairs=pairs,effects=effects),warnings)


def compare(left,right,signals=None):
    """B minus A on intersections only. No interpolation or row-position join."""
    a,b=({r['tick']:r for r in x.rows} for x in (left,right))
    if left.clock!=right.clock and {left.clock,right.clock}-{'tick','t','endo_tick'}:
        raise ValueError('Clock names differ. Explicitly align equivalent axes before comparison.')
    ticks=sorted(a.keys() & b.keys())
    if not ticks:
        raise ValueError('No common ticks to pair')
    common=set(columns(left.rows)) & set(columns(right.rows))
    if signals and not set(signals)<=common:
        raise ValueError('Requested signals missing from at least one run')
    table=[]
    for k in (signals or sorted(common)):
        z=[(t,a[t][k],b[t][k]) for t in ticks if k in a[t] and k in b[t]]
        if not z:
            if signals:
                raise ValueError(f'No paired observations for {k}')
            continue
        x,y=np.array([(p,q) for _,p,q in z],dtype=float).T
        d=y-x
        changed=np.where(d!=0)[0]
        table.append(dict(signal=k,n=len(z),mean_a=float(x.mean()),mean_b=float(y.mean()),
                          mean_delta=float(d.mean()),mean_abs_delta=float(abs(d).mean()),
                          rms_delta=float(np.sqrt(np.mean(d*d))),max_abs_delta=float(abs(d).max()),
                          first_difference=z[int(changed[0])][0] if len(changed) else None,
                          different=len(changed)))
    if not table:
        raise ValueError('No shared observed signals on the same ticks')
    return packet(dict(ticks_paired=len(ticks),only_a=len(a)-len(ticks),only_b=len(b)-len(ticks),
                       signals=len(table),changed_signals=sum(x['different']>0 for x in table)),
                  dict(differences=table,segments_a=left.segments,segments_b=right.segments),
                  left.warnings+right.warnings+['B minus A on the same recorded clock. Check the intervention, seed and initial conditions before attributing effects.'])
