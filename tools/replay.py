"""Replay decisive checks either from the compact examples or the original data."""
import argparse
from pathlib import Path
import tempfile
import json

from mirum_analysis import analyze, compare, verify
from mirum_analysis.flow_replay import replay
from mirum_analysis.provenance import digest, json_text

ROOT=Path(__file__).resolve().parents[1]


def check(condition, detail):
    if not condition:
        raise ValueError('Replay mismatch: '+detail)


def run(args):
    data=ROOT/'examples/recordings'
    verify(data)
    summary={}
    telemetry=analyze(data/'telemetry',only='telemetry,derive,clock')
    tick=telemetry.results['telemetry']['metrics']
    gate=telemetry.results['derive']['metrics']
    timing=telemetry.results['clock']['metrics']
    check((tick['ticks'],timing['intervals'],gate['gate_checks'],gate['gate_mismatches'])==(1000,998,1000,0),'telemetry counts')
    opening=analyze(data/'opening',only='telemetry,pulse,events')
    shared=opening.results['crosscheck']['metrics']
    check(shared==dict(checks=11,disagreements=0),'opening agreement')
    check(opening.results['pulse']['metrics']['firings']==3850,'opening firings')
    summary['telemetry']=dict(ticks=tick['ticks'],intervals=timing['intervals'],gate=gate)
    summary['opening']=shared
    topology=analyze(data/'final_detached_topology.npz')
    g=topology.results['graph']['metrics']
    check(g['min_nodes']==3000 and g['max_arcs']==62814,'detached topology')
    summary['graph']=g
    a=data/'stock.csv.gz'
    original=compare(a,a,arm_a='original',arm_b='repeat')
    change=compare(a,a,arm_a='original',arm_b='withdraw')
    diffs={d['signal']:d['first_difference'] for d in change.results['compare']['tables']['differences']}
    check(original.results['compare']['metrics']['changed_signals']==0,'stock control')
    check([diffs[k] for k in ['drop','vt_unique','td_signal','sie_gate']]==[100,101,102,None],'withdrawal sequence')
    summary['stock_first_difference']=diffs
    from mirum_analysis.periodicity import check_period
    from mirum_analysis import read_ticks
    aura=read_ticks(data/'aura.csv.gz')
    fit=check_period(aura,'sie_v2_valence_01',49.98399679935987,clock='ts')
    check(abs(fit['fit_r2']-.7781313925003054)<1e-9,'Aura period')
    summary['aura_49_984_s_r2']=fit['fit_r2']
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)/'detached'
        opening.save(out)
        summary['saved']=verify(out,[data/'opening'])
    if args.archive:
        check(digest(args.archive)=='626955c48723fd7f0807f874b8af8749c875fb1641d1c4d0c51fd5ba163cc395','source archive')
        r=replay(args.archive)
        check(r['vdm_te']['comparisons']==264 and r['vdm_te']['max_te_error_bits']<1e-12,'historical TE')
        check(r['aura_o']['estimable_positive']==334 and r['aura_o']['estimable_negative']==168,'historical O')
        summary['historical']=r
    if args.rc:
        rc=args.rc/'verification/reference'
        validate=verify(ROOT/'evidence/rc1',[rc])
        job=analyze(rc)
        record=json.loads((args.rc/'evidence/merged/run.json').read_text())
        p=job.results['pulse']['metrics']
        e=job.results['events']['metrics']
        for k in ['firings','updates','threshold_changes','cells_fired','launches','announcements','pulse_log_sha256']:
            check(p[k]==record[k],k)
        for k in ['keystrokes','nonempty_outputs','native_releases']:
            check(e[k]==record[k],k)
        check(e['applied']==sum(record['applied'].values()),'applied')
        check(job.results['crosscheck']['metrics']==dict(checks=21,disagreements=0),'current crosschecks')
        check(job.results['graph']['metrics']['snapshots']==10,'full snapshots')
        summary['rc1']={'recorded_files':validate,'shared':job.results['crosscheck']['metrics']}
    return summary


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--rc',type=Path)
    cli.add_argument('--archive',type=Path)
    print(json_text(run(cli.parse_args())))
