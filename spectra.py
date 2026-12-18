from pathlib import Path
import csv
import hashlib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
from library import scan

def rows(name):
    return [dict(channel=j,H=h,T=t) for j,(h,t) in zip("1234S",[(-837.7,-354.7),(-591.7,-253.6),(-590.6,-232.2),(-529.2,-222.7),(-128.2,70.18)])]

def prepare(sources):
    return [(r.path.name,r.x,r.traces,np.array([]),r.error or "仅回放") for r in sources]

def simulate():
    # Synthetic resonance centers follow the nominal chapter 5 slopes.
    K = np.array([[float(r['H']),float(r['T'])] for r in rows('coefficients')[:4]])
    x = np.linspace(1220,1480,2001)
    seq = []
    for i in range(61):
        h,t = 4*np.sin(i/13), 2*np.sin(i/8)
        z = np.array([1260,1335,1383,1423])+K@[h,t]/1000
        c = -3-sum(15/(1+((x-v)/5)**2) for v in z)
        seq.append((f'模拟 {i:02}',x,[c],z,'模型设定',h,t))
    return seq
