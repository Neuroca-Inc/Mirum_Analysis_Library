#!/usr/bin/env python3
"""Build or serve the offline, observation-only Mirum dashboard.

Examples:
  python run_dashboard.py
  python run_dashboard.py --source path/to/tick_table.csv
  python run_dashboard.py --source run_A.csv --compare run_B.csv --out compare.html
  python run_dashboard.py --source run.csv --watch 30 --port 8765
"""
from __future__ import annotations

import argparse
import base64
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time
from urllib.parse import urlparse
import webbrowser

from dashboard_engine import (build_dataset, historical_tables, read_external,
                              file_sha256, WINDOW_N, WINDOW_STRIDE)

ROOT=Path(__file__).resolve().parent
FIGURES=(
 'fig1_dashboard_heatmap_windows.png',
 'fig2_dashboard_heatmap_regimes.png',
 'fig3_granger_pvals_regime0.png',
 'fig3_granger_pvals_regime4.png',
 'fig4_epci_distribution.png',
 'fig5_multiscale_permutation_entropy.png',
 'fig6_correlation_dimension.png',
 'fig7_complexity_entropy_plane.png',
 'fig8_psd_entropy.png',
)


def load_config_mapping(path: str|None)->dict[str,str]:
    if path is None:return {}
    p=Path(path).resolve(strict=True)
    d=json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(d,dict) or any(not isinstance(v,str) for v in d.values()):
        raise ValueError('--mapping must point to a JSON object of canonical_name: source_column')
    return d


def build_datasets(args) -> list[dict]:
    datasets=[]
    mapping=load_config_mapping(args.mapping)
    srcs=[x for x in [args.source, args.compare] if x]
    for pos,src in enumerate(srcs):
        raw,meta=read_external(src,max_rows=args.max_rows,member=args.member if pos==0 else args.compare_member)
        out=build_dataset(raw,meta,label=args.label if pos==0 and args.label else Path(src).name,
                          window=args.window,stride=args.stride,event_column=args.event_column,
                          max_baselines=args.max_baselines,mapping=mapping)
        datasets.append(out)
    if not args.no_reference or not datasets:
        archive=ROOT/'inputs/legacy_observations.zip'
        cache=ROOT/'inputs/historical_payload.json'
        manifest=ROOT/'inputs/historical_payload_manifest.json'
        cached=None
        if not args.rebuild_reference and cache.exists() and manifest.exists():
            try:
                m=json.loads(manifest.read_text(encoding='utf-8'))
                if (m['engine_sha256']==file_sha256(ROOT/'dashboard_engine.py')
                    and m['archive_sha256']==file_sha256(archive)
                    and m['payload_sha256']==file_sha256(cache)):
                    cached=json.loads(cache.read_text(encoding='utf-8'))
            except (KeyError, ValueError, OSError, json.JSONDecodeError):
                cached=None
        if cached is not None:
            datasets.append(cached)
        else:
            historic=historical_tables(archive)
            datasets.append(build_dataset(historic['trace'],{
                'source_name':'Complexity_Metric_Dashboards.zip / consciousness_package.zip',
                'sha256':'a750c1e16b6f32d7d4dabf991f39d922fdf87d6354e4c4dbce451544a8768391',
                'upstream_archive_sha256':file_sha256(archive),
                'study_date':'2026-02-21',
                'source_kind':'historical published research'},
                label='Historical paper · 15,040 ticks',historical=historic))
    return datasets


def embed_figures()->dict[str,str]:
    result={}
    for name in FIGURES:
        p=ROOT/'research'/'figures'/name
        if p.exists():
            result[name.replace('.png','')]='data:image/png;base64,'+base64.b64encode(p.read_bytes()).decode('ascii')
    return result


def write_dashboard(out:Path,ds:list[dict], *, watch:bool=False)->str:
    html=(ROOT/'dashboard_template.html').read_text(encoding='utf-8')
    plotly=(ROOT/'assets/plotly.min.js').read_text(encoding='utf-8')
    if '__RUNS_JSON__' not in html or '__PLOTLY_JS__' not in html:
        raise ValueError('Dashboard template placeholders missing')
    payload=json.dumps({'runs':ds,'figures':embed_figures()},ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    html=html.replace('__PLOTLY_JS__',plotly).replace('__RUNS_JSON__',payload)
    if watch:
        reload_js="""<script>
(function(){let v=null;setInterval(async()=>{try{const r=await fetch('/_version',{cache:'no-store'});
if(!r.ok)return;const n=await r.text();if(v!==null&&v!==n)location.reload();v=n;}catch(e){}},3500)})();
</script>"""
        html=html.replace('</body>',reload_js+'</body>')
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=out.with_name(out.name+'.temporary')
    temp.write_text(html,encoding='utf-8')
    temp.replace(out)
    return hashlib.sha256(out.read_bytes()).hexdigest()


def watch_loop(args,out:Path,server_version:list[str]):
    tracked=[Path(x).expanduser().resolve() for x in [args.source,args.compare] if x]
    baseline=tuple((p.stat().st_mtime_ns,p.stat().st_size) for p in tracked)
    while True:
        time.sleep(args.watch)
        try:
            current=tuple((p.stat().st_mtime_ns,p.stat().st_size) for p in tracked)
            if current==baseline:
                continue
            datasets=build_datasets(args)
            digest=write_dashboard(out,datasets,watch=True)
            server_version[0]=digest
            baseline=current
            print(f'Observation changed. Read-only dashboard rebuilt: {out}',flush=True)
        except Exception as e:
            print(f'Refresh retained previous dashboard after analysis error: {e}',file=sys.stderr,flush=True)


def serve(out:Path,args,sha:str):
    version=[sha]
    directory=str(out.parent)
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*a,**kw):super().__init__(*a,directory=directory,**kw)
        def do_GET(self):
            if urlparse(self.path).path=='/_version':
                msg=version[0].encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type','text/plain; charset=utf-8')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
                return
            return super().do_GET()
        def log_message(self,fmt,*args):
            # Suppress polling noise from /_version, keep normal request logging.
            if '/_version' not in str(args):super().log_message(fmt,*args)
    host='127.0.0.1'
    server=ThreadingHTTPServer((host,args.port),Handler)
    if args.watch:
        t=threading.Thread(target=watch_loop,args=(args,out,version),daemon=True)
        t.start()
    url=f'http://{host}:{args.port}/{out.name}'
    print('Read-only viewer:',url,flush=True)
    if args.open_browser:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


def parser():
    p=argparse.ArgumentParser(description='Mirum read-only cognitive physiology dashboard. Input sources are never modified.')
    p.add_argument('--source',help='Explicit per-tick scalar telemetry CSV / CSV.GZ / JSONL / JSONL.GZ / ZIP')
    p.add_argument('--compare',help='Optional second per-tick recording for display comparison')
    p.add_argument('--member',help='Explicit ZIP member for --source (when ambiguous)')
    p.add_argument('--compare-member',help='Explicit ZIP member for --compare')
    p.add_argument('--mapping',help='JSON map canonical field names to recording-specific column names')
    p.add_argument('--label',help='Display label for --source')
    p.add_argument('--no-reference',action='store_true',help='Hide historical publication dataset when a new source is supplied')
    p.add_argument('--rebuild-reference',action='store_true',help='Recompute historical dataset directly from archived source, bypassing verified cached measurements')
    p.add_argument('--out',default=str(ROOT/'MIRUM_Dashboard.html'),help='Target HTML file (never the source file)')
    p.add_argument('--window',type=int,default=WINDOW_N,help='Window size for new recordings, default 512')
    p.add_argument('--stride',type=int,default=WINDOW_STRIDE,help='Stride for new recordings, default 64')
    p.add_argument('--max-rows',type=int,default=32768,help='Keep only last N rows from external recordings, default 32768')
    p.add_argument('--event-column',help='Explicit alternative event marker (>0); otherwise historical text_emissions >= 20')
    p.add_argument('--max-baselines',type=int,default=200,help='Maximum seeded no-event EPCI control windows')
    p.add_argument('--watch',type=int,default=0,help='Check explicit source file for changes every N seconds; local browser server remains read-only')
    p.add_argument('--port',type=int,default=8765,help='Local loopback viewer port for --watch/--serve')
    p.add_argument('--serve',action='store_true',help='Serve viewer on 127.0.0.1 without watching source')
    p.add_argument('--open-browser',action='store_true',help='Open local viewer when serving')
    return p


def main(argv:list[str]|None=None)->int:
    p=parser();args=p.parse_args(argv)
    if args.window<32 or args.stride<1 or args.max_rows<args.window:
        p.error('--window >= 32, --stride >= 1, and --max-rows >= --window are required')
    if args.watch<0 or args.max_baselines<0:
        p.error('--watch and --max-baselines cannot be negative')
    if args.compare and not args.source:
        p.error('--compare requires --source')
    if args.no_reference and not args.source:
        p.error('Without --source a historical reference is required')
    out=Path(args.out).expanduser().resolve()
    for src in [args.source,args.compare]:
        if src and Path(src).expanduser().resolve()==out:
            p.error('Output and source must be different paths; refusing to overwrite input')
    try:
        print('Reading original research instruments and observable data...',flush=True)
        datasets=build_datasets(args)
        sha=write_dashboard(out,datasets,watch=bool(args.watch))
    except (OSError, ValueError, json.JSONDecodeError, KeyError) as exc:
        print('Analysis failed:',str(exc),file=sys.stderr)
        return 2
    print(f'PASS | {len(datasets)} dataset(s) | {sum(r["meta"]["n_ticks"] for r in datasets)} observed ticks',flush=True)
    print('Dashboard:',out,flush=True)
    print('SHA-256:',sha,flush=True)
    if args.watch or args.serve:
        serve(out,args,sha)
    return 0


if __name__=='__main__':raise SystemExit(main())
