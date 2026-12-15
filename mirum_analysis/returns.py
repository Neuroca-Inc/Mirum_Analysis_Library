"""Measure text boundaries and recurrent top-k membership on aligned native ticks."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

from .provenance import fresh, output_path

DEFAULT_FIELDS = ('active_synapses', 'connectome_entropy', 'vt_entropy', 'firing_var',
                  'sie_v2_valence_01')
QUANTILES = [0, .025, .5, .975, 1]


def _runs(mask):
    edges = np.diff(np.r_[0, mask, 0].astype(int))
    return zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist())


def split_gaps(text, bridge=2):
    """Return row positions of starts, ends, brief restarts and observed zero runs."""
    if not isinstance(bridge, (int, np.integer)) or bridge < 0:
        raise ValueError('bridge must be a nonnegative integer')
    text = np.asarray(text, dtype=float)
    rises, drops, short, intervals = [], [], [], []
    for i, j in _runs(text == 0):
        intervals.append([i, j-1, j-i])
        if j < len(text) and text[j] > 0:
            (rises if j-i > bridge else short).append(j)
        if j-i > bridge and i > 0 and text[i-1] > 0:
            drops.append(i)
    return rises, drops, short, intervals


def count_pairs(inter, tick, status, ids, minlag=0, *, k=20):
    """Count observed pairs with tick separation strictly greater than minlag.

    Supply either an intersection matrix or a row callback (i, js) -> counts.
    Only one upper-triangle row needs to reside in memory at a time.
    """
    tick, status, ids = map(np.asarray, (tick, status, ids))
    if (not isinstance(minlag, (int, np.integer)) or minlag < 0 or k <= 0
            or not (len(tick) == len(status) == len(ids)) or not (np.diff(tick) > 0).all()):
        raise ValueError('invalid membership width, labels or timestamps')
    groups = ('any_pair', 'text_text', 'text_in_distinct_episodes', 'text_in_same_episode',
              'text_and_no_text', 'no_text_no_text')
    stats = {group: [0, 0, 0., 0., 0] for group in groups}
    for i in np.flatnonzero(status >= 0):
        first = max(i+1, np.searchsorted(tick, int(tick[i])+int(minlag), side='right'))
        js = np.flatnonzero(status[first:] >= 0) + first
        if not len(js):
            continue
        shared = np.asarray(inter(i, js) if callable(inter) else inter[i, js], dtype=float)
        if not ((shared >= 0) & (shared <= k)).all():
            raise ValueError('intersection outside membership width')
        jac = shared / (2*k-shared)
        both = (status[i] == 1) & (status[js] == 1)
        neither = (status[i] == 0) & (status[js] == 0)
        different = ids[i] != ids[js]
        masks = (np.ones(len(js), bool), both, both & different, both & ~different,
                 ~(both | neither), neither)
        for group, mask in zip(groups, masks):
            if not mask.any():
                continue
            n, s, j, high, hits = stats[group]
            a = jac[mask]
            stats[group] = [n+len(a), s+int(shared[mask].sum()), j+float(a.sum()),
                            max(high, float(a.max())), hits+int((a >= .6).sum())]
    return {group: dict(pairs=n, mean_intersection=s/n, mean_jaccard=j/n, maximum=high,
                        J_ge_06=hits, J_ge_06_fraction=hits/n) if n else dict(pairs=0)
            for group, (n, s, j, high, hits) in stats.items()}


def _clock(frame):
    if len(frame) == 0 or not {'t', 'tick'}.intersection(frame.columns):
        raise ValueError('expected a nonempty table with t or tick')
    col = frame['tick'] if 'tick' in frame else frame['t']
    if 'tick' in frame and 't' in frame and not np.array_equal(frame.t, frame.tick):
        raise ValueError('conflicting tick columns')
    values = col.to_numpy(dtype=float)
    if not (np.isfinite(values).all() and np.all(values == np.floor(values))
            and np.all(np.abs(values) < 2**53) and (np.diff(values) > 0).all()):
        raise ValueError('ticks must be strictly increasing, exactly represented integers')
    return values.astype(np.int64)


def _memberships(s):
    population = None
    if 'N' in s:
        n = s.N.to_numpy(dtype=float)
        if not (np.isfinite(n).all() and n[0] >= 1 and n[0].is_integer() and (n == n[0]).all()):
            raise ValueError('N must be a single positive integer')
        population = int(n[0])
    groups = []
    for raw in s['top_hubs_json']:
        group = json.loads(raw) if isinstance(raw, str) else raw
        if (not isinstance(group, list) or not group or
                any(type(v) is not int or v < 0 or population is not None and v >= population
                    for v in group) or len(set(group)) != len(group) or
                groups and len(group) != len(groups[0])):
            raise ValueError('expected equally sized lists of distinct valid hub IDs')
        groups.append(frozenset(group))
    # Compress only recorded IDs. Storage scales with observed membership.
    codes = {}
    columns = [codes.setdefault(v, len(codes)) for row in groups for v in row]
    k = len(groups[0])
    matrix = csr_matrix((np.ones(len(columns), dtype=np.int64), columns,
                         np.arange(len(groups)+1)*k), shape=(len(groups), len(codes)))
    return groups, matrix, k


def _later(overlap, status):
    """Circularly shift the observed labels, keeping missing labels distinct."""
    pos, zero = status == 1, status == 0
    result = dict(text_n=int(pos.sum()), no_text_n=int(zero.sum()), missing=int((status == -1).sum()),
                  observed=None, row_shifts=0)
    if not (pos.any() and zero.any()):
        return result
    transform = np.fft.rfft(overlap)
    def sums(mask):
        return np.rint(np.fft.irfft(transform * np.fft.rfft(mask).conj(), n=len(mask)))
    contrasts = sums(pos)/pos.sum() - sums(zero)/zero.sum()
    result.update(text_mean=float(overlap[pos].mean()), no_text_mean=float(overlap[zero].mean()),
                  observed=float(contrasts[0]), row_shifts=len(status)-1,
                  at_least_observed=int(sum(contrasts[1:] >= contrasts[0])),
                  shift_percentiles=np.quantile(contrasts[1:], [.025, .50, .975]).tolist())
    return result


def analyze(r, s, *, min_lag=0, bridge=2, offsets=(-1, 0, 1), signals=None):
    """Return boundary statistics and one row per supplied snapshot."""
    if not isinstance(min_lag, (int, np.integer)) or min_lag < 0:
        raise ValueError('min_lag must be a nonnegative integer')
    if not isinstance(bridge, (int, np.integer)) or bridge < 0:
        raise ValueError('bridge must be a nonnegative integer')
    if not all(isinstance(v, (int, np.integer)) for v in offsets):
        raise ValueError('offsets must be integers')
    if 'ute_text_count' not in r or 'top_hubs_json' not in s:
        raise ValueError('expected ute_text_count in ticks and top_hubs_json in snapshots')
    ticks, tick = _clock(r), _clock(s)
    if tick[0] < ticks[0] or tick[-1] > ticks[-1]:
        raise ValueError('snapshot outside recording')
    r = r.reset_index(drop=True)
    text = r.ute_text_count.to_numpy(dtype=float)
    if np.isinf(text).any() or np.any(text < 0) or np.any(np.isfinite(text) & (text != np.floor(text))):
        raise ValueError('expected nonnegative integer text counts or missing observations')
    fields = [f for f in DEFAULT_FIELDS if f in r] if signals is None else list(signals)
    if len(set(fields)) != len(fields) or set(fields)-set(r):
        raise ValueError('select distinct numeric signal columns from the tick table')
    data = r[fields].astype(float).replace([np.inf, -np.inf], np.nan)
    delta = data.diff()
    delta.loc[np.r_[False, np.diff(ticks) != 1], :] = np.nan
    ranks = delta.rank(method='min')
    groups, membership, k = _memberships(s)
    starts, ends, short, intervals, spans = [], [], [], [], []
    ids = np.zeros(len(r), dtype=int)
    # Keep an observed edge episode even when a real boundary is censored.
    # Split at missing timestamps or values, including holes inside a short gap.
    for lo, hi in _runs(np.isfinite(text)):
        cuts = [lo, *(lo+1+np.flatnonzero(np.diff(ticks[lo:hi]) != 1)).tolist(), hi]
        for begin, end in zip(cuts, cuts[1:]):
            a, b, _, gaps = split_gaps(text[begin:end], bridge)
            starts.extend(begin+i for i in a)
            ends.extend(begin+i for i in b)
            active = text[begin:end] > 0
            for u, v, length in gaps:
                intervals.append([int(ticks[begin+u]), int(ticks[begin+v]), length])
                if length <= bridge and u > 0 and v+1 < len(active):
                    active[u:v+1] = True
                    short.append(begin+v+1)
            for u, v in _runs(active):
                spans.append((begin+u, begin+v))
                ids[begin+u:begin+v] = len(spans)
    locations = {int(t): i for i, t in enumerate(ticks)}
    status = np.full(len(tick), -1, dtype=int)
    idx = np.zeros(len(tick), dtype=int)
    for j, t in enumerate(tick):
        i = locations.get(int(t))
        if i is not None and np.isfinite(text[i]):
            status[j] = int(text[i] > 0)
            idx[j] = ids[i]

    def border(i):
        t = int(ticks[i])
        left = int(np.searchsorted(tick, t)) - 1
        changes = {f: dict(delta=float(delta.at[i, f]), rank=int(ranks.at[i, f]))
                   for f in fields if pd.notna(delta.at[i, f])}
        info = dict(tick=t, previous_text=int(text[i-1]), text=int(text[i]),
                    delta_and_rank=changes, hub_samples=None, hubs_retained=None)
        if 0 <= left < len(tick)-1:
            info.update(hub_samples=tick[left:left+2].tolist(),
                        hubs_retained=len(groups[left] & groups[left+1]))
        if 'active_synapses' in r:
            series = r.active_synapses
            info['synapses_at_offsets'] = {
                str(d): float(series.at[j]) if (j := locations.get(t+int(d))) is not None
                and pd.notna(series.at[j]) and np.isfinite(series.at[j]) else None for d in offsets}
        for key, field, row in (('previous_input','ute_in_count',i-1), ('active_pre','active_edges',i),
                                ('active_post','active_synapses',i), ('visits_before','vt_visits',i-1),
                                ('visits_at','vt_visits',i)):
            if field in r and pd.notna(r.at[row,field]) and np.isfinite(r.at[row,field]):
                info[key] = float(r.at[row,field])
        return info

    def comparable(mask):
        z = delta.loc[mask].dropna()
        return dict(n=len(z), distribution={f: np.quantile(z[f], QUANTILES).tolist() for f in fields}
                    if len(z) else {})

    first_mask = (status == 1) & (idx == 1)
    counts = Counter(v for j in np.flatnonzero(first_mask) for v in groups[j])
    template = sorted(counts, key=lambda v: (-counts[v], v))[:k]
    overlap = np.array([len(g.intersection(template)) for g in groups]) if template else None
    episodes = []
    for eid, (lo, hi) in enumerate(spans, 1):
        selection = (idx == eid) & (status == 1)
        row = dict(index=eid, first=int(ticks[lo]), end_exclusive=int(ticks[hi-1])+1,
                   snapshots=int(selection.sum()))
        if overlap is not None and selection.any():
            values = overlap[selection]
            row.update(mean_first_set_overlap=float(values.mean()), median_first_set_overlap=float(np.median(values)),
                       max_first_set_overlap=int(values.max()))
        episodes.append(row)
    later = None
    if template:
        sel = tick >= episodes[0]['end_exclusive']
        later = _later(overlap[sel], status[sel])

    def intersections(i, js):
        return (membership[js] @ membership[i].T).toarray().reshape(-1)
    # Membership counts are computed once per row for the requested strict cutoff.
    result = dict(hub_count=k, min_lag=int(min_lag), bridge=int(bridge), signals=fields,
                  observed_zero_text_runs=intervals, text_starts=[border(i) for i in starts],
                  text_ends=[border(i) for i in ends], brief_restarts=ticks[short].tolist(),
                  eligible_differences=delta.notna().sum().astype(int).to_dict(),
                  control_quantiles=QUANTILES,
                  matched_text_controls={str(int(value)): comparable((text == value) & ~r.index.isin(starts))
                                         for value in sorted(set(text[starts]))},
                  brief_restart_control=comparable(r.index.isin(short)), first_template=template or None,
                  frequency_cut=counts[template[-1]] if template else None,
                  tied_at_cut=sum(v == counts[template[-1]] for v in counts.values()) if template else None,
                  episodes=episodes, later_template=later,
                  pairs_after_lag=count_pairs(intersections, tick, status, idx, min_lag, k=k))
    return result, pd.DataFrame(dict(tick=tick, text_status=status, episode=idx, first_set_overlap=overlap))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv')
    p.add_argument('snapshot')
    p.add_argument('out', type=Path)
    p.add_argument('--min-lag', type=int, default=0, help='Only compare snapshots separated by more than this many ticks')
    p.add_argument('--bridge', type=int, default=2, help='Maximum quiet gap within a text episode')
    p.add_argument('--offsets', type=int, nargs='+', default=[-1,0,1], help='Offsets for active_synapses around boundaries')
    p.add_argument('--signals', nargs='+', help='Columns for one-step differences and ranks')
    args = p.parse_args()
    out = output_path(args.out)
    result, obs = analyze(pd.read_csv(args.csv, low_memory=False, float_precision='round_trip'),
                          pd.read_csv(args.snapshot, float_precision='round_trip'),
                          min_lag=args.min_lag, bridge=args.bridge, offsets=args.offsets, signals=args.signals)
    with fresh(out) as folder:
        (folder/'result.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        obs.to_csv(folder/'overlap.csv', index=False)


if __name__ == '__main__':
    main()
