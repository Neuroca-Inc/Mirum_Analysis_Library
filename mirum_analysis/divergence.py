"""Compare closed native pulse journals and forecast the first split in removals.

The forecast uses the birth graph and events through t-1. Removals at t occur
before any new link, spike transfer, or hop at t. The byte comparison includes
line endings and examines decompressed records, including trace-only fields.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import zip_longest
import json
import math
from pathlib import Path
from . import nexus_paths as paths_io

import numpy as np

from . import field, pulse, trails
from .graph_hdf import _canonical, _digest
from .pulse import _require


def root_for(path):
    """Accept the native recording or the enclosing research arm directory."""
    p = Path(path).expanduser().resolve(strict=True)
    candidates = [d for d in (p, p/'run') if paths_io.one(d, 'germ.json').is_file()]
    _require(len(candidates) == 1, 'Select one recording from birth with germ.json')
    return candidates[0].resolve(strict=True)


class _Source:
    def __init__(self, path):
        self.root = root_for(path)
        germ_file = paths_io.one(self.root, 'germ.json')
        germ = field._load(germ_file)
        # Current rc.2 trades edges at encounters. The three experimental
        # trail branches use a different, time-based link law. Only the latter
        # carry a forecast. Both can supply exact paired pulse histories.
        self.rule, self.T, self.files = trails._law(self.root) or (None, None, [germ_file])
        self.germ_id = germ.pop('germ_sha256')
        _require(germ['schema'] == 'vdm.germ.v1' and _digest(_canonical(germ)) == self.germ_id,
                 'Invalid Germ fingerprint')
        self.cfg = cfg = germ['initial_configuration']
        self.n = cfg['N']
        _require(type(self.n) is int and self.n > 0 and type(cfg['seed']) is int and cfg['seed'] >= 0,
                 'Invalid birth population or seed')
        rt = cfg['runtime']
        self.runtime_id = rt['runtime_sha256']
        identity = {k: rt[k] for k in ('version','config_sha256','source_sha256')}
        _require(germ['source_sha256'] == self.runtime_id ==
                 _digest(json.dumps(identity,sort_keys=True).encode()), 'Runtime fingerprint mismatch')
        self.conditions = _canonical({**cfg, 'runtime': {k:v for k,v in rt.items()
                                                        if k not in ('source_sha256','runtime_sha256')}})
        self.seeded = (self.runtime_id in field.BRANCHES and
                       (self.n,cfg.get('k'),cfg.get('hops'),cfg.get('walkers'),cfg.get('launch_mode')) ==
                       (field.N,12,3,27000,'membrane'))
        ends = []
        self.full_closure = True
        for folder in paths_io.sessions(self.root):
            f = paths_io.one(folder, 'runtime_identity.json')
            e = paths_io.one(folder, 'end.json')
            end = field._load(e)
            _require(field._load(f) == end['runtime'] == rt, 'Session runtime disagrees with Germ')
            self.full_closure &= {'active', 'queued', 'seq', 'adc', 'sie'}.issubset(end)
            self.files.extend([f,e])
            ends.append((end['start'],end['next_tick'],end.get('external_text')))
        self.length = 0
        for start,end,text in sorted(ends):
            _require(type(start) is int and type(end) is int and start == self.length and end > start,
                     'Noncontiguous session metadata')
            self.length = end
            self.seeded &= text is False
        _require(self.length, 'No closed pulse session')
        self.digest = sha256()
        self.line = None

    def update(self, line):
        """Digest adapter for pulse._records. Keep just the current record."""
        _require(line.endswith(b'\n'), 'Unterminated pulse record')
        self.digest.update(line)
        self.line = line

    def records(self):
        count = 0
        for tick,native,r in pulse._records(self.root,self.files,self,[],allow_minimal=self.rule is None):
            _require(native and tick == count and r['seq'] == r['adc'] == r['sie'],
                     f'Invalid native pulse or tick gap at {count}')
            _require('topology_edits' in r and 'structural_edges' in r and
                     (self.rule in (None, 'immediate') or
                      ('trace_consolidations' in r and 'trace_expirations' in r)),
                     f'Missing structural journal at {count}')
            count += 1
            yield r
        _require(count == self.length, 'Missing pulse records')

    def initial(self):
        if self.seeded:
            rng = np.random.default_rng(self.cfg['seed'])
            w = rng.uniform(0.,1.,self.n).astype(np.float32)
            noise = rng.uniform(-field.NOISE,field.NOISE,self.n)
            _,digest,pairs = field.birth_draws(rng,w,noise,return_pairs=True)
            return pairs,digest
        # For other explicitly declared laws, invert the first available
        # native checkpoint with the ordered journal of structural edits.
        from .graph import load_snapshot
        first = next(iter(sorted((self.root/'engrams').glob('*.h5'))),None)
        _require(first is not None, 'An unrecognized birth sampler requires a native checkpoint')
        self.files.append(first)
        snapshot = load_snapshot(first)
        a = snapshot.adjacency
        _require(snapshot.clocks['germ_sha256'] == self.germ_id and a.shape == (self.n,self.n)
                 and (a != a.T).nnz == 0 and not a.diagonal().any(), 'Incompatible Germ or sparse graph')
        boundary = snapshot.clocks['tick']
        _require(0 <= boundary < self.length, 'Invalid checkpoint boundary')
        pairs = {(int(i),int(j)) for i,j in zip(*a.nonzero()) if i<j}
        # A remove/add in one step toggles twice.
        for r in self.records():
            drops,adds = _edits(r,self.n)
            pairs ^= drops
            pairs ^= adds
            if r['tick'] == boundary:
                break
        self.digest = sha256()
        return pairs,_digest(_canonical(sorted(pairs)))


def _compatible(a,b,strict):
    _require(a.conditions == b.conditions, 'Mismatched seed, launch configuration or runtime configuration')
    if a.germ_id == b.germ_id:
        return True
    _require(not strict, 'Distinct immutable Germ identities')
    _require(a.seeded and b.seeded and a.runtime_id != b.runtime_id,
             'Distinct Germs require known branch fingerprints and matched birth conditions')
    return False


def supports(a,b=None,*,strict_germ=False):
    """Metadata-only discovery. Actual analysis checks the sparse birth graph."""
    try:
        left = _Source(a)
        if b is not None:
            _compatible(left,_Source(b),strict_germ)
        return True
    except (ValueError,TypeError,OSError,KeyError,AttributeError):
        return False


def _edits(r,n):
    drops,adds=set(),set()
    for act,u,v,_ in r['topology_edits']:
        _require(type(u) is int and type(v) is int and 0 <= u < v < n, 'Invalid link endpoints')
        dst = drops if act == 'remove' else adds
        _require((act == 'add' or act == 'remove' and not adds) and (u,v) not in dst,
                 'Duplicate or out-of-order topology edit')
        dst.add((u,v))
    return drops,adds


class _Forecast:
    """Event-driven lifetime replay. One strength deadline per live unordered pair."""
    def __init__(self,rule,T,birth):
        self.rule,self.T = rule,T
        self.s = dict.fromkeys(birth,float(T))
        self.trace = {}
        self.due = defaultdict(set)
        self.due[T] = set(birth)

    def _death(self,k):
        s = self.s[k]
        if self.rule == 'strength_or_trace':
            s = max(s,self.trace.get(k,(0,0))[0])
        return math.ceil(s)

    def predict(self,t):
        return self.due.get(t,set())

    def advance(self,t,r,adds,fired):
        # Only called after the removal prediction has been compared.
        for k in self.due.pop(t,()):
            del self.s[k]
            self.trace.pop(k,None)
        for k in adds:
            _require(k not in self.s, 'Added live pair')
            self.s[k] = t+self.T
            self.due[t+self.T].add(k)
        _require(len(self.s) == r['structural_edges'], f'Incorrect structural count at tick {t}')
        if self.rule != 'immediate':
            # As in old_filter.py, use observed consolidations from the
            # previous trajectory, verifying endpoint, mass and deposit count.
            for u,v,n in r['trace_expirations']:
                k = (u,v)
                if k in self.trace:
                    when,count = self.trace.pop(k)
                    _require(math.ceil(when) == t and n == count, 'Inconsistent trace expiration')
            for u,v,n,e,s,total in r['trace_consolidations']:
                k = (u,v)
                _require((u in fired or v in fired) and k in self.trace, 'Invalid transfer')
                old = self._death(k)
                when,count = self.trace.pop(k)
                E = when-t
                S = max(0.,self.s[k]-t)
                _require(E>0 and n==count and abs((E/self.T)**2-e)<1e-9 and
                         abs((S/self.T)**2-s)<1e-9 and abs(e+s-total)<1e-9, 'Wrong transfer mass')
                self.s[k] = t+math.hypot(S,E)
                self._reschedule(k,old)
        hops = Counter(tuple(sorted((o['source'],o['node']))) for o in r['observations'] if o['hop']>0)
        for k,n in hops.items():
            _require(k in self.s, 'Arrival outside live graph')
            old = self._death(k)
            impulse = self.T*math.sqrt(n)
            if self.rule == 'immediate':
                self.s[k] = t+math.hypot(self.s[k]-t,impulse)
            else:
                when,count = self.trace.get(k,(t,0))
                _require(when >= t, 'Unreported trace expiration')
                self.trace[k] = (t+math.hypot(when-t,impulse),count+n)
            self._reschedule(k,old)

    def _reschedule(self,k,old):
        new = self._death(k)
        if old != new:
            self.due[old].remove(k)
            if not self.due[old]:
                del self.due[old]
            self.due[new].add(k)


def _boundary(t,pa,pb,aa,ab,adds_a,adds_b):
    res = dict(first_rule_tick=t,predicted_removals_a=len(pa),predicted_removals_b=len(pb),
               actual_removals_a=len(aa),actual_removals_b=len(ab),
               predicted_extra_removals=len(pb)-len(pa),extra_removals=len(ab)-len(aa),
               predicted_pairs_matched=(pa==aa and pb==ab),
               predicted_a_only=len(pa-pb),predicted_b_only=len(pb-pa),
               actual_a_only=len(aa-ab),actual_b_only=len(ab-aa))
    rows = [dict(tick=t,u=k[0],v=k[1],predicted_a=k in pa,predicted_b=k in pb,
                 actual_a=k in aa,actual_b=k in ab,reformed_a=k in aa and k in adds_a,
                 reformed_b=k in ab and k in adds_b)
            for k in sorted(pa|pb|aa|ab)]
    return res,rows


def analyze(a,b,*,strict_germ=False):
    """Return an instrument packet on a pair of closed birth histories, ordered A then B."""
    left,right = _Source(a),_Source(b)
    same = _compatible(left,right,strict_germ)
    predictive = left.rule is not None and right.rule is not None
    warnings = []
    if predictive:
        pairs_a,digest_a = left.initial()
        pairs_b,digest_b = right.initial()
        _require(pairs_a == pairs_b, 'Different initial topology')
    else:
        _require(same, 'Direct native pulse comparison requires the same Germ')
        digest_a = digest_b = None
        warnings.append('Direct journal comparison. Link-lifetime forecasts require a recorded trail law.')
    if not (left.full_closure and right.full_closure):
        warnings.append('At least one control supplies only a closed interval and runtime identity. '
                        'Its final subscriber and walker state have no separate receipt.')
    if not same:
        warnings.append('Different immutable Germ digests. The two known runtimes share birth conditions, seed and initial graph.')
    if predictive and (not left.seeded or not right.seeded):
        warnings.append('Birth topology reconstructed retrospectively by sparse checkpoint inversion.')
    if left.length != right.length:
        warnings.append('Comparisons end at the shorter history. Both journals are checked through their own ends.')
    if 'immediate' in (left.rule,right.rule) and left.rule != right.rule:
        warnings.append('Immediate records omit trace fields. The byte prefix can end before physical observables differ.')
    m = dict(seed=left.cfg['seed'],same_germ=same,germ_sha256_a=left.germ_id,germ_sha256_b=right.germ_id,
             rule_a=left.rule,rule_b=right.rule,unit_lifetime_a=left.T,unit_lifetime_b=right.T,
             runtime_sha256_a=left.runtime_id,runtime_sha256_b=right.runtime_id,
             birth_graph_sha256_a=digest_a,birth_graph_sha256_b=digest_b,
             closure_state_a=left.full_closure, closure_state_b=right.full_closure,
             forecast_applicable=predictive,initial_edges=len(pairs_a) if predictive else None,
             ticks_a=left.length,ticks_b=right.length,compared_ticks=min(left.length,right.length),
             first_rule_tick=None,first_firing_set_tick=None,first_byte_difference_tick=None,
             first_changed_spikes_tick=None,first_changed_observations_tick=None,
             first_changed_topology_edits_tick=None,first_changed_structural_edges_tick=None,
             first_changed_threshold_changes_tick=None,predicted_pairs_matched=None,
             predicted_removals_a=None,actual_removals_a=None,predicted_removals_b=None,
             actual_removals_b=None,extra_removals=None,predicted_extra_removals=None)
    tables = dict(different_firers=[],removals=[],transfers_on_split=[])
    if predictive:
        fa,fb = _Forecast(left.rule,left.T,pairs_a),_Forecast(right.rule,right.T,pairs_b)
    h = sha256()
    length = count = 0
    for t,(x,y) in enumerate(zip_longest(left.records(),right.records())):
        if x is None or y is None:
            continue
        if m['first_byte_difference_tick'] is None:
            if left.line == right.line:
                h.update(left.line)
                length += len(left.line)
                count += 1
            else:
                m['first_byte_difference_tick'] = t
        for key in ('spikes','observations','topology_edits','structural_edges','threshold_changes'):
            attr = 'first_changed_'+key+'_tick'
            if m[attr] is None and x[key]!=y[key]:
                m[attr] = t
        if m['first_firing_set_tick'] is None or m['first_rule_tick'] is None:
            fired_a = {z[1] for z in x['spikes']}
            fired_b = {z[1] for z in y['spikes']}
            if m['first_firing_set_tick'] is None and fired_a!=fired_b:
                m['first_firing_set_tick'] = t
                for side,ids in [('a',fired_a-fired_b),('b',fired_b-fired_a)]:
                    tables['different_firers'] += [dict(tick=t,side=side,cell=i) for i in sorted(ids)]
        if predictive and m['first_rule_tick'] is None:
            pa,pb = fa.predict(t),fb.predict(t)
            aa,adds_a = _edits(x,left.n)
            ab,adds_b = _edits(y,right.n)
            if pa!=pb or aa!=ab:
                split,table = _boundary(t,pa,pb,aa,ab,adds_a,adds_b)
                m.update(split)
                tables['removals'] = table
                for side,r in [('a',x),('b',y)]:
                    for i,j,n,e,s,total in r.get('trace_consolidations',[]):
                        if (i,j) in aa^ab:
                            tables['transfers_on_split'].append(dict(side=side,tick=t,u=i,v=j,
                                crossings=n,trace=e,strength_before=s,strength_after=total))
                if not split['predicted_pairs_matched']:
                    warnings.append('Predicted and observed removal sets disagree. Inspect the pair table.')
                if any(m[k] is not None and m[k]<t for k in
                       ('first_changed_topology_edits_tick','first_changed_observations_tick','first_firing_set_tick')):
                    warnings.append('Earlier dynamics differ. Each forecast uses its branch’s own prior history.')
                del fa,fb
            else:
                _require(pa==aa and pb==ab, f'Both histories conflict with the removal prediction at tick {t}')
                fa.advance(t,x,adds_a,fired_a)
                fb.advance(t,y,adds_b,fired_b)
    m.update(identical_journals=(count == left.length == right.length),
             identical_pulse_records=count,identical_pulse_bytes=length,
             common_uncompressed_sha256=h.hexdigest(),pulse_sha256_a=left.digest.hexdigest(),
             pulse_sha256_b=right.digest.hexdigest())
    return dict(metrics=m,tables=tables,warnings=warnings,inputs=left.files+right.files)
