"""Run the complete applicable panel, check coverage and verify all input receipts."""
import argparse
from pathlib import Path
from . import analyze, verify
from .provenance import json_text, output_path
def check(job, expected):
    sections=job.results
    absent=set(expected)-set(sections)
    if absent:raise ValueError('Missing requested measurements: '+', '.join(sorted(absent)))
    if sections.get('crosscheck',{}).get('metrics',{}).get('disagreements',0):
        raise ValueError('Cross-stream disagreement. Inspect the comparison table.')
    if sections.get('derive',{}).get('metrics',{}).get('gate_mismatches',0):
        raise ValueError('Gate mismatch. Inspect the derived series.')
    return {k:v['warnings'] for k,v in sections.items() if v.get('warnings')}
def run(root, output, required=(), *, cells=False):
    root=Path(root).resolve(strict=True)
    out=output_path(output)
    if out.exists() or out.is_symlink():raise FileExistsError(out)
    job=analyze(root)
    job.save(out/'full')
    results={'recording':verify(out/'full',[root]),'sections':list(job.results)}
    results['warnings']=check(job,required)
    if cells:
        src=root/'engrams'
        extra=analyze(src,only='pulse')
        extra.save(out/'all-cells')
        results['checkpoints']=verify(out/'all-cells',[src])
        results['checkpoint_warnings']=check(extra,['pulse'])
    (out/'COMPLETE.json').write_text(json_text(results),encoding='utf-8')
    return results
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path');p.add_argument('-o','--output',required=True)
    p.add_argument('--require',default='',help='Comma-separated extra coverage requirements. All discovered tools run.')
    p.add_argument('--cells',action='store_true',help='Also inspect membrane parameters across compatible HDF5 engrams.')
    opts=p.parse_args()
    result=run(opts.path,opts.output,[s.strip() for s in opts.require.split(',') if s.strip()],cells=opts.cells)
    print(json_text(result))
if __name__=='__main__':main()
