from pathlib import Path
import csv
import hashlib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '02_论文正文' / '第五章_计算V0.1'
GROUPS = {'U':'MI  ·  厚膜升湿','D':'MI  ·  厚膜降湿','M':'MI  ·  薄膜湿度','L':'LPFG  ·  湿度'}

def rows(name):
    with (BASE / (name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def key(r):
    return r['group'], int(r['n'])

def read():
    frames = {g:[] for g in GROUPS}
    checks = {key(r):r['pass_grid']=='True' for r in rows('consistency')}
    peaks = {}
    for r in rows('features'):
        if r['smooth']=='5' and r['width']=='11':
            peaks.setdefault(key(r), []).append(float(r['nm']))
    for r in rows('manifest'):
        g,n = key(r)
        path = ROOT / r['path']
        if hashlib.sha256(path.read_bytes()).hexdigest() != r['sha256']:
            raise ValueError(f'原谱校验失败 {path}')
        x,a,b,c = np.loadtxt(path,delimiter=',',skiprows=1).T
        x *= 1e9
        z = np.array(peaks.get((g,n),[]))
        state = {True:'两法一致',False:'定位分歧',None:'单法定位'}[checks.get((g,n))]
        if np.any(np.diff(x)<=0):
            state,z = '重复波长',np.array([])
        frames[g].append((path.name,x,[c,a,b],z,state))
    return frames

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
