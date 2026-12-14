"""Check overlapping native observations. Keep each clock and unit explicit."""
from .scalar import packet


def reconcile(results):
    tick = results.get('telemetry',{}).get('tables',{}).get('ticks',[])
    pulse = results.get('pulse',{}).get('metrics',{})
    events = results.get('events',{}).get('metrics',{})
    graphs = results.get('graph',{}).get('tables',{}).get('snapshots',[])
    if not tick:
        return
    first,last=tick[0]['tick'],tick[-1]['tick']
    rows=[]
    def check(signal, observed, other, value, at=None):
        if value is None or observed is None:
            return
        rows.append(dict(signal=signal,observed=observed,against=other,value=value,
                         tick=at,agrees=bool(observed==value)))
    def stream(m, start, end, count, label, pairs):
        if count not in m:
            return
        check('first_tick',first,label+'.'+start,m.get(start))
        check('last_tick',last,label+'.'+end,m.get(end))
        check('tick_count',len(tick),label+'.'+count,m[count])
        if (first,last,len(tick))!=(m.get(start),m.get(end),m[count]):
            return
        for k,v in pairs:
            if all(k in r for r in tick):
                check('sum.'+k,sum(r[k] for r in tick),label+'.'+v,m.get(v))
    stream(pulse,'start_tick','end_tick','updates','pulse',
           [('pulse_spikes','firings'),('pulse_launch_count','launches'),('pulse_changed','tau_changes'),
            ('vt_visits','announcements')])
    if events.get('schema')=='mirum_motor':
        stream(events,'first_tick','last_tick','completed_ticks','events',[('ute_in_count','applied')])
    if graphs:
        lookup={r['tick']:r for r in tick}
        for g in graphs:
            if g['layout']=='engram-v2' and g['tick'] in lookup and g['self_loops']==0 and \
                    g['directed_arc_count']==2*g['reciprocal_pairs']:
                check('active_synapses',lookup[g['tick']].get('active_synapses'),
                      'graph.reciprocal_pairs',g['reciprocal_pairs'],g['tick'])
    if rows:
        conflicts=sum(not r['agrees'] for r in rows)
        notes=['Cross-stream disagreements require inspection of the recording, clocks and counting rules.'] if conflicts else []
        return packet(dict(checks=len(rows),disagreements=conflicts),dict(comparisons=rows),notes)
