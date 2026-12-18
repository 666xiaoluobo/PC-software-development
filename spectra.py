from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
from library import scan

from analysis_core import COEFF, track

def prepare(sources,profile):
    return [(r.path.name,r.x,r.traces,z,status) for r,(z,status) in zip(sources,track(sources,profile))]

def simulate():
    K = COEFF[:4]
    x = np.linspace(1220,1480,2001)
    seq = []
    for i in range(61):
        h,t = 4*np.sin(i/13), 2*np.sin(i/8)
        z = np.array([1260,1335,1383,1423])+K@[h,t]/1000
        c = -3-sum(15/(1+((x-v)/5)**2) for v in z)
        seq.append((f'模拟 {i:02}',x,[c],z,'模型设定',h,t))
    return seq
