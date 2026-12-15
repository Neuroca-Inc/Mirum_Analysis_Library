"""Compare 1,000 unpaced ticks of stock rc.2 with and without the Nexus tap."""
from pathlib import Path
import os, sys, json, time, subprocess, hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mirum_analysis import nexus_driver as driver, compare
from mirum_analysis.nexus_paths import one

def main():
    rt=Path(os.environ["MIRUM_RUNTIME"]).resolve(strict=True)
    root=Path(sys.argv[1]).resolve()
    if root.is_relative_to(rt) or root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Choose a separate output folder")
    root.mkdir(mode=0o700)
    native=root/'control'
    tapped=root/'observed'
    cfg=dict(seed=317,neurons=60,k=6,walkers=72,hops=3,hz=1000000,ticks=1000,every=250,keep=2)
    germ=driver.create_germ(rt, root/'birth',cfg)
    env=dict(os.environ, PYTHONHASHSEED='0',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    control="""
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from vdm_rt.nexus import Nexus
from vdm_rt.identity.germ import Germ
from vdm_rt.engram.engram_v2_container import EngramPolicy
source,root=map(Path,sys.argv[2:4])
g=Germ.from_dict(json.loads(source.read_bytes()))
b=g.initial_configuration
session=root/"session-control"
nx=Nexus(run_dir=str(session),N=b["N"],k=b["k"],walkers=b["walkers"],hops=b["hops"],
         hz=1000000, seed=b["seed"],checkpoint_every=0,log_every=1)
assert not nx.use_time_dynamics
(root/"germ.json").write_bytes(source.read_bytes())
nx.attach_full_engram(g,directory=root/"engrams",policy=EngramPolicy(engram_every=250,engram_keep=2))
end=nx.run(max_endo_ticks=1000)
(session/"end.json").write_text(json.dumps(dict(start=0,next_tick=end,runtime=nx.runtime_identity,external_text=False)))
"""
    report={'params':cfg}
    for tag,cmd in [('control',[sys.executable,'-B','-P','-c',control,str(rt),str(germ),str(native)]),
                    ('observed',driver.prepare(rt,tapped,cfg,birth=germ))]:
        start=time.monotonic()
        with (root/(tag+'.log')).open('xb') as log:
            subprocess.run(cmd,stdout=log,stderr=log,env=env,check=True,cwd=root)
        report[tag+'_seconds']=time.monotonic()-start
        print(tag,report[tag+'_seconds'],flush=True)
    run=tapped/'run'
    result=compare(native,run,only="divergence",strict_germ=True).results["divergence"]["metrics"]
    assert result["identical_journals"] and result["identical_pulse_records"]==cfg['ticks'],result
    report.update(divergence=result)
    pulse=one(run,'pulses.jsonl')
    report['pulse_bytes']=pulse.stat().st_size
    with pulse.open('rb') as f: report['sha256']=hashlib.file_digest(f,"sha256").hexdigest()
    obs=0
    with one(run,'bus.jsonl').open() as f:
        for i,line in enumerate(f):
            b=json.loads(line)
            assert b['tick']==i and b['seq']==b['adc']==b['sie']
            obs+=len(b['observations'])
    report['observations']=obs
    assert i+1==cfg['ticks']
    assert json.loads(one(run,'journal_status.json').read_bytes())['complete']
    print(json.dumps(report,indent=2))
    (root/'replay.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
