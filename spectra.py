from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
from library import scan

from analysis_core import COEFF, track

def prepare(sources,profile,windows=None):
    return [(r.path.name,r.x,r.traces,z,status) for r,(z,status) in zip(sources,track(sources,profile,windows))]

DEFAULT_SIM=dict(frames=61,period=1000,humidity=4.,temperature=2.,noise=0.,seed=42,wave='正弦',fault='正常')


def simulate(config=None):
    cfg={**DEFAULT_SIM,**(config or {})}
    rng=np.random.default_rng(cfg['seed'])
    x=np.linspace(1220,1480,2001)
    seq=[]
    for i in range(cfg['frames']):
        phase=i/(cfg['frames']-1)
        if cfg['wave']=='正弦':
            h,t=cfg['humidity']*np.sin(i/13),cfg['temperature']*np.sin(i/8)
        else:
            factor=phase if cfg['wave']=='斜坡' else float(phase>=.5)
            h,t=cfg['humidity']*factor,cfg['temperature']*factor
        event=cfg['fault'] if .45<=phase<=.55 else '正常'
        z=np.array([1260,1335,1383,1423])+COEFF[:4]@[h,t]/1000
        if event=='D3 失谷':
            z=np.delete(z,2)
        c=-3-sum(15/(1+((x-v)/5)**2) for v in z)
        c+=rng.normal(0,cfg['noise']+(.8 if event=='噪声突增' else 0),len(x))
        if event=='D3 失谷':
            z=np.array([])  # Never renumber the remaining channels.
        state='模型设定' if event=='正常' else event
        seq.append((f'模拟 {i:02}',x,[c],z,state,h,t))
    return seq
