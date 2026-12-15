"""Compare a harmonic, a step and their combination in a selected cycle."""
import argparse
import json

import numpy as np

from .phase_lock import TAU, check, layout, read_table, table_arguments


def inspect(file, signals, period, *, at=None, drop=None, context=1,
            tick_column='t', time_column='ts', first=None, last=None, origin=None):
    """Select an explicit step or a common maximum one-tick decrease."""
    signals = list(signals)
    drops = [] if drop is None else [drop] if isinstance(drop, str) else list(drop)
    check(signals and len(set(signals)) == len(signals), 'choose distinct signals')
    check((at is not None) != bool(drops), 'specify either a transition tick or drop channels')
    check(isinstance(context, int) and context >= 1, 'context length must be a positive integer')
    keys = list(dict.fromkeys(signals + drops))
    fingerprint, rows = read_table(file, keys, tick_column=tick_column, time_column=time_column,
                                   first=first, last=last)
    check(np.isfinite(rows[keys].to_numpy(dtype=float)).all(), 'missing or nonfinite signals')
    t = rows[tick_column].to_numpy()
    x = rows[time_column].to_numpy(dtype=float)
    edges, idx = layout(x, period, origin, minimum_cycles=1)
    changes = {}
    for key in drops:
        delta = np.diff(rows[key].to_numpy(dtype=float))
        i = int(np.argmin(delta))
        check(delta[i] < 0, f'no decrease in {key}')
        changes[key] = dict(tick=int(t[i+1]), delta=float(delta[i]))
    if drops:
        ticks = {row['tick'] for row in changes.values()}
        check(len(ticks) == 1, 'drop channels have no common maximum decrease')
        at = ticks.pop()
    pos = int(np.searchsorted(t, at))
    check(pos < len(t) and t[pos] == at, 'selected tick outside the requested window')
    j = int(np.searchsorted(idx, pos, side='right') - 1)
    check(0 <= j < len(idx)-1, 'selected tick outside the complete cycles')
    lo, hi = map(int, idx[j:j+2])
    check(pos > lo, 'the cycle needs observations before the step')
    phase = TAU * (x[lo:hi] - edges[j]) / period
    harmonic = np.column_stack([np.ones(len(phase)), np.sin(phase), np.cos(phase)])
    step = (t[lo:hi] >= at).astype(float)
    y = rows.iloc[lo:hi][signals].to_numpy(dtype=float)
    var = y.var(axis=0)
    models = {}
    for label, design in [('harmonic', harmonic),
                          ('step_only', np.column_stack([harmonic[:,0], step])),
                          ('harmonic_plus_step', np.column_stack([harmonic, step]))]:
        coef, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
        check(rank == design.shape[1], f'{label} is rank deficient')
        residual = y - design @ coef
        model = dict(r2=[1-float(err/v) if v else None
                         for err, v in zip(residual.var(axis=0), var)])
        if label != 'step_only':
            z = coef[1] + 1j * coef[2]
            floor = 256*np.finfo(float).eps*np.max(np.abs(y),axis=0)
            model.update(phase_deg=[float(np.angle(c, deg=True)) if abs(c)>eps else None
                                    for c, eps in zip(z, floor)], amplitude=np.abs(z).tolist())
        if label != 'harmonic':
            model['step'] = coef[-1].tolist()
        models[label] = model
    before = rows.iloc[max(0,pos-context):pos][keys]
    after = rows.iloc[pos:pos+context][keys]
    return dict(source_sha256=fingerprint, tick_column=tick_column, time_column=time_column,
                period=period, cycle_start=float(edges[j]), post_hoc=bool(drops),
                window=[int(t[0]),int(t[-1])], transition_tick=int(at), cycle_number=j+1,
                cycle_bounds_inclusive=[int(t[lo]),int(t[hi-1])], largest_one_tick_drops=changes,
                context=context, before_rows=len(before), from_rows=len(after),
                means_before=before.mean().to_dict(), means_from=after.mean().to_dict(),
                model_signal_order=signals, models=models)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    table_arguments(parser, 'channels to fit')
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--at', type=int, help='first tick of the step')
    selection.add_argument('--drop', nargs='+', help='require the same strongest drop on these channels')
    parser.add_argument('--context', type=int, default=1, help='mean support per side, in ticks')
    opts = vars(parser.parse_args(argv))
    print(json.dumps(inspect(opts.pop('table'), **opts), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
