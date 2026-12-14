"""One dispatcher for native instruments. Historical sources are data, never plugins."""
from __future__ import annotations
import importlib
import platform
from dataclasses import dataclass
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
from . import __version__, ingest, scalar
from .provenance import publish, receipts, tracked

# This order is also the order in the report.
INSTRUMENTS = {
    'telemetry': 'Observed ticks, source segments, signal inventory and missing intervals',
    'derive': 'H, topological adjustment, entropy, dissipative fraction and cached SIE gate audit',
    'clock': 'Positive adjacent wall-time intervals within sessions and state correlations',
    'response': 'UTE episodes and onset contrasts with matched quiet windows',
    'dynamics': 'Complexity, spectra, avalanches, regimes, recurrence and controls',
    'flow': 'Directed lag tests, shift controls and Gaussian information decomposition',
    'periodicity': 'Endogenous and elapsed-time fits under interval controls',
    'events': 'Motor releases and receptor delivery, or separate historical Aura decoding',
    'pulse': 'Pulse propagation, threshold changes, sensitivity and Walker Bus evidence',
    'graph': 'Sparse snapshots, topology, geometry, hubs, territory and interval change',
    'crosscheck': 'Automatic agreement checks for overlapping telemetry, pulse, motor and checkpoint observations',
    'compare': 'Paired B minus A differences on observed ticks'
}
TICK = tuple(INSTRUMENTS)[:7]
FILES = ('events','pulse','graph')


@dataclass
class Job:
    metadata: dict
    results: dict
    roots: list[Path]

    def save(self, output):
        return publish(self,output)


def _graphpath(path):
    if path.is_dir():
        options=[path/n for n in ('engrams','snapshots') if (path/n).is_dir()]
        if len(options)>1:
            raise ValueError('Select either engrams or snapshots explicitly')
        if options:
            return options[0]
    return path


def discover(path):
    """Choose by file identity. Ambiguous run contents need explicit selection."""
    p=Path(path).expanduser().resolve(strict=True)
    if p.is_file():
        n=p.name.lower()
        if n.startswith(('motor_traces','utd_events','utd_macro_events')):
            return ['events']
        if n.startswith(('pulses.','bus_trace.','presentation.','spike_feedback.','difference.')) or n.endswith('_motion.csv'):
            return ['pulse']
        if p.suffix.lower() in ('.npz','.json'):
            from .graph import load_snapshot
            load_snapshot(p)
            return ['graph']
        if p.suffix.lower() in ('.h5','.hdf5'):
            return ['graph']
        return list(TICK)
    candidates=[]
    names={f.name for folder in [p,*p.glob('session-*')] for f in folder.iterdir() if f.is_file()}
    if any(n+s in names for n in ingest.NAMES for s in ingest.COMPRESSIONS):
        candidates.extend(TICK)
    if any(n.startswith(('motor_traces.','utd_events.','utd_events_')) for n in names):
        candidates.append('events')
    if any(n.startswith(('pulses.','bus_trace.','spike_feedback.','presentation.json')) for n in names) or (p/'reconstruction').is_dir() or ('swaps.csv' in names and 'comparisons.json' in names):
        candidates.append('pulse')
    if any(f.suffix.lower() in ('.h5','.hdf5','.npz') for f in _graphpath(p).iterdir()):
        candidates.append('graph')
    if not candidates:
        raise ValueError('No recognized inputs. Select an individual file and --only instrument.')
    return candidates


def _dependencies():
    result={'python':platform.python_version()}
    for dep in ['numpy','scipy','zstandard','h5py']:
        try:
            result[dep]=version(dep)
        except PackageNotFoundError:
            continue
    return result


def _metadata(roots,before,used,params):
    return dict(schema='mirum.analysis/1',version=__version__,environment=_dependencies(),
                roots=[p.name for p in roots],inputs=receipts(used,roots,before),
                parameters=params)


def _signals(chosen,rows):
    if chosen is not None:
        if not chosen or len(set(chosen))!=len(chosen) or isinstance(chosen,str):
            raise ValueError('Supply distinct signal names in a list')
        invalid=set(chosen)-set(scalar.columns(rows))
        if invalid:
            raise ValueError(f'Signals not present: {sorted(invalid)}')
    return chosen


def analyze(path, *, only=None, signals=None, seed=0, width=8, null_draws=499, **load_options):
    """Compute in memory. Use job.save('new-directory') for a verified report."""
    p=Path(path).expanduser().resolve(strict=True)
    if isinstance(only,str):
        only=only.split(',')
    selected=discover(p) if only is None else list(only)
    if not selected or set(selected)-set(TICK+FILES) or len(selected)!=len(set(selected)):
        raise ValueError(f'Choose distinct instruments from {TICK+FILES}')
    if seed<0:
        raise ValueError('A nonnegative seed is required')
    before=tracked(p)
    used,results=[],{}
    opts={k:v for k,v in load_options.items() if v is not None}
    if set(TICK).intersection(selected):
        rec=ingest.load(p,**opts)
        rows=rec.rows
        _signals(signals,rows)
        used.extend(rec.inputs)
        if signals and len(signals)==1 and 'flow' in selected:
            if only:
                raise ValueError('Flow requires at least two signals')
            selected.remove('flow')
            rec.warnings.append('Flow skipped because only one signal was chosen.')
    elif opts or signals:
        raise ValueError('Signal and tick options require a tick instrument.')
    if set(FILES).intersection(selected) and any(k in opts for k in ('arm','start','stop','member','clock')):
        raise ValueError('Tick slicing applies to tick instruments only. Use --only to avoid mixed scopes.')
    for name in INSTRUMENTS:
        if name not in selected:
            continue
        if name in FILES:
            mod=importlib.import_module('.'+name,__package__)
            packet=mod.analyze(_graphpath(p) if name=='graph' else p,seed=seed)
            used.extend(packet['inputs'])
        elif name=='telemetry':
            packet=scalar.telemetry(rec)
        elif name=='derive':
            packet=scalar.derive(rows)
        elif name=='clock':
            packet=scalar.clock(rec)
        elif name=='response':
            packet=scalar.response(rows,seed=seed,signals=signals,width=width)
        elif name=='dynamics':
            from . import dynamics
            packet=dynamics.analyze_signals(rows,signals=signals,seed=seed)
        elif name=='flow':
            from . import flow
            packet=flow.analyze(rows,seed=seed,columns=signals,null_draws=null_draws)
        elif name=='periodicity':
            from . import periodicity
            packet=periodicity.analyze(rows,seed=seed,signals=signals,
                                      boundaries=[x['first_tick'] for x in rec.segments])
        results[name]=packet
    from .reconcile import reconcile
    agreement=reconcile(results)
    if agreement:
        results['crosscheck']=agreement
    params=dict(command='run',only=selected,signals=signals,seed=seed,width=width,null_draws=null_draws,**opts)
    meta=_metadata([p],before,used,params)
    if set(TICK).intersection(selected):
        meta['acquisition']=dict(clock=rec.clock,warnings=rec.warnings,rows=len(rows),
                                 first=rows[0]['tick'],last=rows[-1]['tick'],segments=rec.segments)
    return Job(meta,results,[p])


def compare(a,b, *, arm_a=None, arm_b=None, signals=None, **load_options):
    paths=[Path(f).expanduser().resolve(strict=True) for f in (a,b)]
    before={k:v for root in paths for k,v in tracked(root).items()}
    opts={k:v for k,v in load_options.items() if v is not None}
    left,right=[ingest.load(p,arm=arm,**opts) for p,arm in zip(paths,(arm_a,arm_b))]
    _signals(signals,left.rows)
    params=dict(command='compare',arm_a=arm_a,arm_b=arm_b,signals=signals,**opts)
    data=scalar.compare(left,right,signals)
    meta=_metadata(paths,before,left.inputs,params)
    meta['inputs'] += [dict(r,root=1) for r in receipts(right.inputs,[paths[1]],before)]
    return Job(meta,{'compare':data},paths)
