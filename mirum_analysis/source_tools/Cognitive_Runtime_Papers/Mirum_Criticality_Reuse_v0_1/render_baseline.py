#!/usr/bin/env python3
"""Render read-only original/shuffle/block-shuffle reference diagnostics.

Input must be the archived tick-level table or a compatible CSV with complete,
contiguous endogenous tick labels. The output consists solely of offline plots.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mirum_criticality_probe import psd, detect_avalanches_excess, block_shuffle, iaaft_surrogate


def draw(input_file:Path, out_dir:Path, signal_column:str, tick_column:str,
         begin:int, end:int, quantile:float, seed:int, block_length:int,
         band:tuple[float,float], nperseg:int, iaaft_iterations:int)->None:
    data=pd.read_csv(input_file,usecols=[tick_column,signal_column])
    data=data[data[tick_column].between(begin,end)].sort_values(tick_column)
    ticks=data[tick_column].to_numpy(int)
    x=data[signal_column].to_numpy(float)
    if len(x)<128 or not np.isfinite(x).all() or not np.all(np.diff(ticks)==1):
        raise ValueError('Select a complete contiguous segment')
    rng=np.random.default_rng(seed)
    samples={'historical':x,'iid shuffle':rng.permutation(x)}
    samples['block shuffle']=block_shuffle(x,block_length,rng)
    samples['IAAFT']=iaaft_surrogate(x,rng,iaaft_iterations)
    out_dir.mkdir(parents=True,exist_ok=True)

    plt.figure(figsize=(8,5))
    for label,v in samples.items():
        beta,f,p=psd(v,band[0],band[1],nperseg)
        ok=(f>0)&(p>0)
        plt.loglog(f[ok],p[ok],label=f'{label}, beta={beta:.3f}',alpha=.78)
    plt.xlabel('Cycles per endogenous update (cycles / endo_tick)')
    plt.ylabel('Power spectral density')
    plt.title(f'Criticality spectral control | {signal_column} | endo_tick {begin}..{end}')
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_dir/'psd_controls.png',dpi=160)
    plt.close()

    plt.figure(figsize=(8,5))
    for label,v in samples.items():
        threshold=float(np.quantile(v,quantile))
        _,sizes=detect_avalanches_excess(v,threshold)
        unique,counts=np.unique(sizes[sizes>0],return_counts=True)
        if len(unique):
            ccdf=np.cumsum(counts[::-1])[::-1]/counts.sum()
            plt.loglog(unique,ccdf,marker='.',linestyle='none',label=f'{label} (n={len(sizes)})',alpha=.78)
    plt.xlabel('Avalanche size: summed excess above within-series quantile')
    plt.ylabel('CCDF P(size >= s)')
    plt.title(f'Burst-size distributions | q={quantile} | {signal_column}')
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_dir/'avalanche_ccdf_controls.png',dpi=160)
    plt.close()


def main()->None:
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--signal-column',required=True)
    parser.add_argument('--endo-tick-column',required=True)
    parser.add_argument('--start-endo-tick',type=int,required=True)
    parser.add_argument('--end-endo-tick',type=int,required=True)
    parser.add_argument('--q',type=float,default=.75)
    parser.add_argument('--seed',type=int,default=0)
    parser.add_argument('--block-length',type=int,default=32)
    parser.add_argument('--iaaft-iterations',type=int,default=100)
    parser.add_argument('--fmin',type=float,default=.005)
    parser.add_argument('--fmax',type=float,default=.15)
    parser.add_argument('--nperseg',type=int,default=1024)
    args=parser.parse_args()
    draw(args.input,args.output_dir,args.signal_column,args.endo_tick_column,args.start_endo_tick,args.end_endo_tick,
         args.q,args.seed,args.block_length,(args.fmin,args.fmax),args.nperseg,args.iaaft_iterations)

if __name__=='__main__':main()
