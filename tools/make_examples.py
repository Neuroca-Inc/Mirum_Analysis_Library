"""Rebuild the small real-data examples from two trusted, extracted sources."""
import argparse
import csv
import gzip
import io
import json
import shutil
from contextlib import contextmanager
from pathlib import Path

from mirum_analysis.ingest import load
from mirum_analysis.provenance import digest,fresh,json_text,seal


@contextmanager
def output(path):
    with path.open('xb') as fp, gzip.GzipFile(fileobj=fp,mode='wb',filename='',mtime=0) as dest:
        yield dest


def project(src,target,fields):
    with gzip.open(src,'rt',encoding='utf-8') if src.suffix=='.gz' else src.open() as inp:
        with output(target) as gz, io.TextIOWrapper(gz,encoding='utf-8',newline='') as buf:
            wr=csv.DictWriter(buf,fieldnames=fields,lineterminator='\n',extrasaction='ignore')
            wr.writeheader()
            for r in csv.DictReader(inp):
                wr.writerow(r)


def build(raw,rc,out):
    rc=rc/'verification/reference'
    logs=sorted(rc.glob('session-*/events.jsonl'))
    with fresh(out) as tmp:
        sources=[]
        for src in logs:
            dst=tmp/'telemetry'/src.parent.name
            dst.mkdir(parents=True)
            with output(dst/'events.jsonl.gz') as stream:
                for x in load(src).rows:
                    stream.write((json.dumps(dict(msg='tick',**x),allow_nan=False,separators=(',',':'))+'\n').encode())
            sources.append(src)
            for n in ('runtime_identity.json','end.json'):
                f=src.with_name(n)
                shutil.copyfile(f,dst/n)
                sources.append(f)
        first=logs[0].parent
        small=tmp/'opening'
        small.mkdir()
        for basename in ('pulses','motor_traces','events'):
            src=first/(basename+'.jsonl')
            with src.open('rb') as file, output(small/(src.name+'.gz')) as dest:
                for line in file:
                    obj=json.loads(line)
                    if basename=='events' and obj.get('msg')!='tick':
                        continue
                    if (obj.get("endo_tick",obj.get("tick",obj.get("t"))) or 0)>=32:
                        break
                    dest.write(line)
            if src not in sources:
                sources.append(src)
        src=raw/'Mirum_Pulse_Study/stock/results/ticks.csv'
        project(src,tmp/'stock.csv.gz','arm t n origins n_raw pos neg drop vt_unique vt_entropy vt_coverage sie_gate sie_runtime_valence_01 sie_v2_cached_valence_01 td_signal edges_active'.split())
        sources.append(src)
        src=raw/'vdm_data_analysis/Aura_VDM/aura_analysis_bundle/data/packages/tick_table_full.csv.gz'
        project(src,tmp/'aura.csv.gz','t ts connectome_entropy active_edges active_synapses avg_weight sie_v2_reward_mean sie_v2_valence_01 vt_entropy b1_value b1_z td_signal firing_var ute_in_count ute_text_count has_input'.split())
        sources.append(src)
        src=raw/'Mirum_Walker_Bus_20261213/snapshots/final_detached_topology.npz'
        shutil.copyfile(src,tmp/src.name)
        sources.append(src)
        (tmp/'origins.json').write_text(json_text([dict(source=('rc1/'+f.relative_to(rc).as_posix() if
            f.is_relative_to(rc) else 'Analysis_Tools/'+f.relative_to(raw).as_posix()),sha256=digest(f))
            for f in sources]))
        seal(tmp)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('raw',type=Path)
    cli.add_argument('rc',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    build(args.raw,args.rc,args.out)
