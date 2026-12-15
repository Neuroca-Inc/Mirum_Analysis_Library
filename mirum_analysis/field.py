"""Reconstruct the Mirum W field from native, closed, whole recordings.

No runtime imports. Discovery inspects metadata only. See docs/field.md for
the exact branch and recording scopes and the two-by-two offline controls.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from . import nexus_paths as paths_io

import numpy as np

from . import ingest
from .graph_hdf import _canonical, _digest, read_hdf

N = 1000
START, TAIL = 100, 300
ALPHA, BETA, DOMAIN, NOISE = .25, .10, 1.1, .02
CONFIG = '8dc6b527c92cd08ff5bb02a75117728049246cf376196744df9c6d7db2e8eda2'
# Runtime SHA-256 covers the version, configuration and complete Python source.
BRANCHES = {
    '33d0cd554bda85e51fb3599323de9320b216097f36362e32cebb6ab3c93e5f82': 'snow',
    'd3a1eb6ebc3d47385169f4cd7528ea2f5db3ccf8a2ee0cac484307332a1d6a5e': 'trace',
    '60ce75e88e42bc49443ea660d8403350699502213c7922ad4ef6ba842a8a887d': 'strength',
}
CONDITIONS = ('actual', 'no_return', 'fixed_gate', 'open')
BAND = (.005, .15)
GATE_KEYS = ('sie_gate', 'sie_runtime_valence_01', 'sie_v2_cached_valence_01')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _load(file):
    require(file.is_file() and file.stat().st_size < 65536, f'Missing or oversize {file.name}')
    obj = json.loads(file.read_bytes(), object_pairs_hook=ingest.unique)
    require(isinstance(obj,dict), f'Invalid {file.name}')
    return obj


def _stream_parts(folder, stem):
    parts=[]
    for d in [*sorted((folder/'archived').glob('*')),folder]:
        found = paths_io.streams(d, stem)
        require(len(found)<=1, f'Ambiguous {stem} stream in {d.name}')
        parts.extend(found)
    require(parts, f'Missing {stem} stream')
    return parts


def _layout(root):
    folders = paths_io.sessions(root)
    require(folders, 'Field replay needs a recording from birth')
    germ_path=paths_io.one(root, 'germ.json')
    germ=_load(germ_path)
    paths=[germ_path]
    sessions=[]
    expected=0
    for folder in folders:
        runtime_path,end_path=paths_io.one(folder, 'runtime_identity.json'),paths_io.one(folder, 'end.json')
        identity,end=map(_load,(runtime_path,end_path))
        require(type(end['start']) is int and end['start']==expected
                and type(end['next_tick']) is int and end['next_tick']>expected
                and end['external_text'] is False, 'Expected consecutive sessions from zero without external text')
        require(identity==end['runtime']==germ['initial_configuration']['runtime'],
                'Incompatible field session')
        events=_stream_parts(folder,'events')
        motor=_stream_parts(folder,'motor_traces')
        sessions.append((end,events,motor))
        paths.extend([runtime_path,end_path,*events,*motor])
        expected=end['next_tick']
    germ_id = germ.pop('germ_sha256')
    require(germ['schema']=='vdm.germ.v1' and _digest(_canonical(germ))==germ_id, 'Invalid Germ')
    cfg = germ['initial_configuration']
    digest = identity['runtime_sha256']
    basic = {k:identity[k] for k in ('version','source_sha256','config_sha256')}
    require(digest in BRANCHES and identity['version']=='0.6.0-rc.2' and identity['config_sha256']==CONFIG
            and digest==_digest(json.dumps(basic,sort_keys=True).encode())
            and germ['source_sha256']==digest and cfg['runtime']==identity==end['runtime'],
            'Field replay requires a compatible runtime and configuration')
    require((cfg['N'],cfg['k'],cfg['hops'],cfg['walkers'],cfg['launch_mode'])==(N,12,3,27000,'membrane')
            and type(cfg['seed']) is int and cfg['seed']>=0, 'Incompatible field protocol')
    snapshots = sorted((root/'engrams').glob('*.h5'))
    require(snapshots and all(p.is_file() for p in snapshots), 'Expected at least one HDF5 checkpoint')
    graphs = paths_io.streams(root, 'graph')
    require(len(graphs)<=1, 'Ambiguous graph stream')
    paths.extend([*snapshots,*graphs])
    require(all(p.resolve().is_relative_to(root) for p in paths), 'File outside recording')
    return cfg, germ_id, paths, sessions, snapshots, graphs


def supports(path) -> bool:
    """Quick recognition. Analyze validates contents and catches truncated logs."""
    try:
        _layout(Path(path).expanduser().resolve(strict=True))
        return True
    except (KeyError, ValueError, TypeError, OSError, AttributeError, RuntimeError):
        return False


def _rows(path):
    with ingest.stream(path) as stream:
        for i,line in enumerate(stream,1):
            if line.strip():
                row = json.loads(line,object_pairs_hook=ingest.unique)
                require(isinstance(row,dict), f'{path.name} expected object at line {i}')
                yield row


def _events(sessions):
    keep = (*GATE_KEYS, 'tick','firing_var','avg_weight','pulse_spikes','sie_hsi_norm','v2_selected_valence')
    events = []
    receipts = defaultdict(list)
    last = -1
    total = 0
    for end, event_logs, motor_logs in sessions:
        start, stop = end['start'], end['next_tick']
        for r in (r for path in event_logs for r in _rows(path)):
            if r.get('msg')!='tick':
                continue
            t = r['tick']
            require(type(t) is int and t==len(events)<stop and r.get('endo_tick',t)==t and r.get('t',t)==t,
                    'Unordered or conflicting event ticks')
            require(all(type(r[k]) in (int,float) and math.isfinite(r[k]) for k in keep),
                    f'Invalid field sample at {t}')
            require(type(r['pulse_spikes']) is int and 0<=r['pulse_spikes']<=N, 'Invalid firing count')
            events.append({k:r[k] for k in keep})
            total+=r['pulse_spikes']
        require(len(events)==stop and total==end['total_firings'],
                'Missing ticks or inconsistent cumulative spike total')
        for r in (r for path in motor_logs for r in _rows(path)):
            if r.get('trace_kind')=='receptor_applied':
                t = r['tick']
                require(type(t) is int and start<=t<stop and t>=last
                        and r['source'] in ('reafference','somatosensory')
                        and r['application_completed'] is True and len(r['batches'])==r['batch_count'],
                        'Unrecognized receptor source or order')
                last=t
                for b in r['batches']:
                    rec=b['native_receipt']
                    ids=rec['indices']
                    require(type(ids) is list and ids==sorted(set(ids)) and all(type(i) is int and 0<=i<N for i in ids)
                            and math.isfinite(rec['amplitude']), 'Invalid receptor batch')
                    receipts[t].append(rec)
    require(not receipts[0], 'Birth must precede receptor returns')
    return events, receipts


def birth_draws(rng, w, noise, *, return_pairs=False):
    """Account for RNG used by the one-time graph draw without invoking Mirum.
    Reconstruct unordered edges, then independently compare their initial hash.
    The W stream does not share the subsequent structural sampler.
    """
    a = np.maximum(0., (ALPHA * DOMAIN * w * (1 - w) + noise).astype(np.float32))
    omega = -BETA * DOMAIN * w
    mass = a.astype(np.float64)
    mass = mass / mass.sum() * N
    small = list(np.flatnonzero(mass < 1))
    large = list(np.flatnonzero(mass >= 1))
    prob, alias = np.ones(N, np.float32), np.zeros(N, np.int32)
    while small and large:
        u, v = small.pop(), large.pop()
        prob[u], alias[u] = mass[u], v
        mass[v] -= 1. - mass[u]
        (small if mass[v] < 1 else large).append(v)

    def sample(n):
        k = rng.integers(0, N, size=n)
        return np.where(rng.random(n) >= prob[k], alias[k], k)

    def affinity(u, v):
        return a[u] * a[v] - .1 * np.abs(omega[u] - omega[v])

    pairs = set()
    maximum = float(a.max())
    for u in range(N):
        js = np.unique(sample(64))
        js = js[js != u]
        score = affinity(u, js)
        js, score = js[score > 0], score[score > 0]
        if len(js):
            count = min(len(js), round((.5 + .5 * float(a[u]) / maximum) * 12))
            for v in js[np.argpartition(score, -count)[-count:]]:
                pairs.add(tuple(sorted((u, int(v)))))
    products = {e: float(w[e[0]]) * float(w[e[1]]) for e in pairs}
    cutoff = .1 * float(np.mean(list(products.values())))
    pairs = {e for e, product in products.items() if product >= cutoff}
    # At birth the bridge-only disjoint set starts as isolated nodes.
    parent = list(range(N))
    def leader(k):
        while k != parent[k]:
            k = parent[k]
        return k
    accepted = 0
    for attempts in range(1, 24 * 64 + 1):
        u, v = sorted((int(sample(1)[0]), int(sample(1)[0])))
        if (u, v) in pairs or leader(u) == leader(v) or affinity(u, v) <= 0:
            continue
        parent[leader(v)] = leader(u)
        pairs.add((u, v))
        accepted += 1
        if accepted == 24:
            break
    edge_bytes = np.asarray(sorted(i * N + j for i, j in pairs), '<i4').tobytes()
    if return_pairs:
        return attempts, _digest(edge_bytes), pairs
    return attempts, _digest(edge_bytes)


def _compare_graph(graph_path, timeline, initial):
    for t,(r,ref) in enumerate(zip(_rows(graph_path),timeline,strict=True)):
        require(type(r['tick']) is int and r['tick']==t and r['field_sha256']==ref['post_field_sha256'],
                f'Graph field digest mismatch at tick {t}')
        if not t:
            require(r['edge_sha256']==initial, 'Initial graph digest mismatch')


def _check_snapshots(paths, germ_id, timeline):
    checks=[]
    for path in paths:
        d=read_hdf(path)
        t=d['tick']
        require(d['layout']=='engram-v2' and d['germ_sha256']==germ_id and d['branch_id']=='main'
                and 0<=t<len(timeline), 'Inconsistent v2 checkpoint identity')
        w=d['W']
        require(w.dtype==np.dtype('<f4') and w.shape==(N,), 'Unexpected field layout')
        digest=_digest(w.tobytes())
        require(digest==timeline[t]['post_field_sha256'], f'W digest mismatch at {t}')
        checks.append(dict(completed_tick=t,next_tick=d['next_tick'],w_sha256=digest))
    checks.sort(key=lambda r:r['next_tick'])
    require(len({r['next_tick'] for r in checks})==len(checks), 'Duplicate checkpoint boundary')
    return checks


def _reconstruct(events,receipts,seed):
    g_fixed = float(np.mean([e['sie_gate'] for e in events[-TAIL:]]))
    rng = np.random.default_rng(seed)
    w0 = rng.uniform(0., 1., N).astype(np.float32)
    fields = {name:w0.copy() for name in CONDITIONS}
    verified = hashlib.sha256()
    timeline = []
    for t,evt in enumerate(events):
        gate, global_sie, cached = (evt[k] for k in GATE_KEYS)
        require(gate == max(global_sie,cached) and 0<=gate<=1, f'Gate mismatch at {t}')
        if t:
            require(cached == events[t-1]['v2_selected_valence'], f'Cached gate mismatch at {t}')
        for rec in receipts[t]:
            ids, amp = rec['indices'], rec['amplitude']
            require(fields['actual'][ids].tolist() == rec['before_w'], f'Pre-return mismatch at {t}')
            for name in ('actual','fixed_gate'):
                w = fields[name]
                w[ids] = np.clip(w[ids] + .01 * amp, 0., 1.)
            require(fields['actual'][ids].tolist() == rec['after_w'], f'Post-return mismatch at {t}')
        row = dict(tick=t, gate=gate, fixed_gate=g_fixed, receptor_batches=len(receipts[t]),
                   v2_cache=cached, global_valence=global_sie, pulse_spikes=evt['pulse_spikes'])
        structural_noise = rng.uniform(-NOISE, NOISE, N)
        if t == 0:
            attempts, initial_graph = birth_draws(rng,w0,structural_noise)
        noise = rng.uniform(-NOISE, NOISE, N)
        for name, w in fields.items():
            row[name + '_var'] = float(w.var())
            g = g_fixed if name in ('fixed_gate', 'open') else gate
            dw = ALPHA * DOMAIN * w * (1 - w) + noise + (-BETA * DOMAIN * w)
            fields[name] = np.clip(w + g * dw, 0., 1.).astype(np.float32)
        measured = row['actual_var']
        require(measured == evt['firing_var'], f'Pre-step variance mismatch at {t}')
        expected_hsi = 2 * (1 - min(1., abs(measured - .15) / .15)) - 1
        require(evt['sie_hsi_norm'] == expected_hsi, f'Global HSI mismatch at {t}')
        actual = fields['actual']
        raw = actual.astype('<f4', copy=False).tobytes()
        row['post_mean'] = float(actual.mean())
        row['post_field_sha256'] = _digest(raw)
        require(row['post_mean'] == evt['avg_weight'], f'Post-step mean mismatch at {t}')
        verified.update(raw)
        timeline.append(row)
    persistence = 1 - g_fixed * DOMAIN * (ALPHA - BETA)
    expected = ((g_fixed * NOISE)**2 / 3) / (1 - persistence**2) if abs(persistence)<1 else None
    return timeline, dict(initial_field_sha256=_digest(w0.astype('<f4').tobytes()),
                          initial_graph_sha256=initial_graph, bridge_attempts=attempts,
                          concatenated_post_w_sha256=verified.hexdigest(), fixed_gate=g_fixed,
                          fixed_point=1-BETA/ALPHA, linear_persistence=persistence,
                          linear_stationary_variance=expected)


def _correlation(x,y):
    if np.ptp(x)==0 or np.ptp(y)==0:
        return None
    return float(np.corrcoef(x,y)[0,1])


def _tables(timeline):
    from scipy.signal import welch
    def array(key,start):
        return np.array([r[key] for r in timeline[start:]],float)
    windows, fits, curves = [], [], []
    steps = len(timeline)
    require(steps>0, 'Empty field recording')
    for start in dict.fromkeys((0,START,max(0,steps-TAIL))):
        if start>=steps:
            continue
        cols={k:array(k+'_var',start) for k in CONDITIONS}
        x=cols['actual']
        spikes=array('pulse_spikes',start)
        gap=array('v2_cache',start)-array('global_valence',start)
        row=dict(first_tick=start,last_tick=steps-1,ticks=len(x),v2_wins=int((gap>0).sum()),
                 v2_ties=int((gap==0).sum()),global_wins=int((gap<0).sum()),
                 mean_gate=float(array('gate',start).mean()),mean_post_w=float(array('post_mean',start).mean()),
                 total_spikes=int(spikes.sum()),corr_var_spikes=_correlation(x,spikes))
        for k,v in cols.items():
            row['mean_var_'+k]=float(v.mean())
            if k!='actual':
                row['corr_actual_'+k]=_correlation(x,v)
                row['rms_difference_'+k]=float(np.sqrt(np.mean((x-v)**2)))
        windows.append(row)
    if steps-START < 2:
        return windows, fits, curves
    for window in (1024,256):
        n = min(steps-START,window)
        power={}
        fit=dict(first_tick=START,last_tick=steps-1,requested_nperseg=window,nperseg=n,
                 segments=1+(steps-START-n)//(n-n//2),fmin=BAND[0],fmax=BAND[1])
        for name in CONDITIONS:
            series=array(name+'_var',START)
            f,p=welch(series,fs=1.,nperseg=n,window='hann',detrend='constant')
            if np.ptp(series)==0:
                p.fill(0.)
            band=(f>=BAND[0]) & (f<=BAND[1])
            mask=band & np.isfinite(p) & (p>0)
            fit['bins_'+name]=int(mask.sum())
            fit['beta_'+name]=(-float(np.polyfit(np.log(f[mask]),np.log(p[mask]),1)[0])
                               if mask.sum()>=3 else None)
            power[name]=p
        fits.append(fit)
        curves.extend(dict(requested_nperseg=window,cycles_per_tick=float(freq),in_band=bool(band[i]),
                           **{name:float(p[i]) for name,p in power.items()}) for i,freq in enumerate(f))
    return windows, fits, curves


def analyze(path, *, seed=0):
    """Use the recorded Germ seed. No independent random null is sampled."""
    root = Path(path).expanduser().resolve(strict=True)
    try:
        cfg, germ_id, inputs, sessions, snapshots, graphs = _layout(root)
        events, receipts = _events(sessions)
        steps=len(events)
        timeline, metrics = _reconstruct(events,receipts,cfg['seed'])
        checks = _check_snapshots(snapshots,germ_id,timeline)
        if graphs:
            _compare_graph(graphs[0],timeline,metrics['initial_graph_sha256'])
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError(f'Invalid native field recording ({exc})') from exc
    windows, fits, curves = _tables(timeline)
    runtime = cfg['runtime']['runtime_sha256']
    metrics.update(arm=BRANCHES[runtime],runtime_sha256=runtime,germ_sha256=germ_id,
                   recorded_seed=cfg['seed'],neurons=N,ticks=steps,first_tick=0,last_tick=steps-1,
                   verified_field_hashes=steps if graphs else None,hdf5_matches=len(checks),
                   verified_pre_step_variances=len(timeline), verified_global_hsi=len(timeline),
                   verified_receptor_batches=sum(map(len,receipts.values())),
                   v2_gate_wins=windows[0]['v2_wins'],
                   corr_var_spikes_from_100=windows[1]['corr_var_spikes'] if steps>START else None,
                   corr_actual_open_from_100=windows[1]['corr_actual_open'] if steps>START else None)
    # Name spectral metrics by effective length. Short recordings can clip
    # both requested windows to the same number of samples.
    for fit in fits:
        for name in ('actual','open'):
            metrics[f"beta_{name}_{fit['nperseg']}"]=fit['beta_'+name]
    warnings=['Open reference shares the initial field and noise. Its constant gate is the recorded mean '
              f'at ticks {max(0,steps-TAIL)}–{steps-1}. The controls reconstruct W only.']
    if not fits:
        warnings.append('Fewer than two samples from tick 100. No post-startup Welch estimates.')
    if metrics['linear_stationary_variance'] is None:
        warnings.append('Stationary linear variance is undefined because the linearized field does not contract.')
    if not graphs:
        warnings.append('No graph.jsonl inside the recording. Verified W from checkpoint bytes, '
                        'per-tick variance and mean. Other per-tick field digests are reconstructed.')
    if any(v is None for row in windows+fits for v in row.values()):
        warnings.append('Undefined correlation or spectral fit due to a constant signal or too few bins.')
    return dict(metrics=metrics,inputs=inputs,warnings=warnings,
                tables=dict(field_ticks=timeline,field_windows=windows,welch_fits=fits,
                            welch_power=curves,field_checkpoints=checks))
