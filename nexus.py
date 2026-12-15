#!/usr/bin/env python3
"""Build and start Nexus on the selected Linux work volume."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
BASE=Path(__file__).resolve().parent
NATIVE=BASE/'native'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',default=os.getenv('MIRUM_WORKSPACE') or BASE.parent/'Mirum_Workspace',type=Path)
    parser.add_argument('--runtime',default=os.getenv('MIRUM_RUNTIME'),type=Path)
    parser.add_argument('--branch',type=Path,action='append',default=[],help='additional trusted runtime root')
    parser.add_argument('--input',type=Path,action='append',default=[],help='read-only sources, repeatable')
    parser.add_argument('--register',type=Path,help='import a register CSV, duplicate files are ignored')
    parser.add_argument('--fps',type=int,choices=range(5,61),metavar='5..60',default=30)
    parser.add_argument('--build-only',action='store_true')
    parser.add_argument('--no-build',action='store_true')
    parser.add_argument('--software',action='store_true',help='select Mesa CPU rendering')
    parser.add_argument('--smoke',type=Path,help='render the app offscreen to a fresh directory and exit')
    parser.add_argument('--allow-unisolated-source-tools',action='store_true',help='explicitly trust historical scripts outside bubblewrap')
    args=parser.parse_args()
    if args.software or args.smoke:
        os.environ['LIBGL_ALWAYS_SOFTWARE']='1'
    os.environ['NEXUS_BIN']=str(NATIVE/'build')
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
    os.environ.setdefault('TMPDIR',str(NATIVE/'build'))
    (NATIVE/'build').mkdir(exist_ok=True)
    if not args.no_build:
        subprocess.run(['make','--no-print-directory','-C',str(NATIVE),'-j2','PYTHON='+sys.executable],check=True)
    if args.build_only: return 0
    from mirum_analysis.nexus_service import Nexus, serve
    ws=Nexus(args.workspace,args.runtime,args.input,register=args.register,branches=args.branch,
             allow_unisolated_source_tools=args.allow_unisolated_source_tools)
    try:
        cmd=[str(NATIVE/'build'/'nexus'),str(args.fps)]
        if args.smoke:
            args.smoke.mkdir(mode=0o700,parents=True,exist_ok=False)
            cmd.append(str(args.smoke.resolve()))
        with subprocess.Popen(cmd,cwd=NATIVE,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            try: serve(ws,child)
            except KeyboardInterrupt: child.terminate()
            return child.wait()
    finally:
        ws.close()
if __name__=='__main__':
    try: sys.exit(main())
    except (ValueError,ImportError,OSError,subprocess.CalledProcessError) as e: sys.exit(str(e))
