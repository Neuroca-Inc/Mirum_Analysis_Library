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
                r=lookup[g['tick']]
                check('structural_edges',r.get('structural_edges'),
                      'graph.reciprocal_pairs',g['reciprocal_pairs'],g['tick'])
                check('active_synapses',r.get('active_synapses'),
                      'graph.field_active_pairs',g.get('field_active_pairs'),g['tick'])
                if r.get('structural_edges') is None and 'field_active_pairs' not in g:
                    # Preserve the legacy graph check and label its assumption explicitly.
                    check('active_synapses',r.get('active_synapses'),
                          'graph.reciprocal_pairs_legacy_proxy',g['reciprocal_pairs'],g['tick'])
    if rows:
        conflicts=sum(not r['agrees'] for r in rows)
        notes=['Cross-stream disagreements require inspection of the recording, clocks and counting rules.'] if conflicts else []
        return packet(dict(checks=len(rows),disagreements=conflicts),dict(comparisons=rows),notes)


def journal_checks(root, ticks, used, agreement):
    """Cross-check the independent writer receipt against physical journals.

    A native v1 writer unlinks streams without records. Include all inspected
    files in the report's ordinary input digests. Never create logical aliases.
    """
    import json
    from .nexus_paths import one, PREFIXED
    from .ingest import unique
    if not root.is_dir():
        return agreement
    receipt = one(root, 'journal_status.json')
    if not receipt.is_file() or not PREFIXED.fullmatch(receipt.name):
        return agreement
    if receipt.stat().st_size > 1024 * 1024:
        raise ValueError('Oversized journal receipt')
    data = json.loads(receipt.read_bytes(), object_pairs_hook=unique)
    if (not isinstance(data, dict) or data.get('schema') != 'nexus.journals.v1'
            or not isinstance(data.get('streams'), dict)):
        raise ValueError('Unknown Nexus journal receipt')
    from ._ring_schema import METRICS
    used.append(receipt)
    checks = []
    def check(key, a, b, against):
        checks.append(dict(signal=key, observed=a, value=b, against=against,
                           agrees=bool(a == b), tick=None))
    check('writer.complete', data.get('complete') is True, True, 'clean close')
    check('writer.unclean_exit', data.get('unclean_exit') is False, True, 'clean close')
    check('writer.lost', data.get('lost'), 0, 'no lost records')
    check('writer.pending_messages', data.get('pending_messages'), 0, 'input channel drained')
    per_tick = {'telemetry', 'pulses', 'bus', 'maps', 'motor', 'aperture', 'ute'}
    streams = data['streams']
    names = set(METRICS) - {'commands'}
    check('writer.streams', set(streams) == names, True, 'stream schema')
    for name in sorted(names.intersection(streams)):
        part = streams[name]
        if not isinstance(part, dict) or any(type(part.get(k)) is not int or part[k] < 0
                for k in ('published','written','lost','bytes')):
            raise ValueError(f'Malformed Nexus journal receipt for {name}')
        check(name+'.lost', part['lost'], 0, 'no lost records')
        check(name+'.written', part['written'], part['published'], 'published')
        if name in per_tick:
            check(name+'.cadence', part['written'], ticks, 'one record per completed tick')
        file = one(root, name+'.jsonl')
        size = 0
        if file.is_file():
            used.append(file)
            size = file.stat().st_size
        check(name+'.bytes', size, part['bytes'], 'journal receipt')
    if agreement is None:
        agreement = packet({'checks': 0, 'disagreements': 0}, {})
    metrics = agreement['metrics']
    failures = sum(not row['agrees'] for row in checks)
    metrics['journal_checks'] = len(checks)
    metrics['journal_disagreements'] = failures
    metrics['checks'] += len(checks)
    metrics['disagreements'] += failures
    agreement['tables']['journal_checks'] = checks
    if failures:
        agreement['warnings'].append('Writer receipt or journal coverage disagrees. Inspect journal_checks.')
    return agreement
