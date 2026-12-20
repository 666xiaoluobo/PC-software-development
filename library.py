"""Read-only directory adapter. No automatic channel substitution."""
import hashlib
import re
import csv
from pathlib import Path
from dataclasses import dataclass

import numpy as np


@dataclass
class Source:
    path: Path
    digest: str
    x: np.ndarray
    traces: tuple
    error: str = ''
    labels: tuple = ('C','A','B')
    units: tuple = ('dB','dBm','dBm')
    schema: str = ''


def order(path):
    return [int(s) if s.isdigit() else s.casefold() for s in re.split(r'(\d+)',str(path))]


def columns(header):
    names=[v.strip().lower() for v in next(csv.reader([header]))]
    skip=int(names[0] in ('','index','unnamed: 0'))
    names=names[skip:]
    if names==['wavelength','power1','power2','power3']:
        return skip,[3,1,2],('C','A','B'),('dB','dBm','dBm')
    if len(names)!=2 or not re.fullmatch(r'(wavelength|wl|波长)(?:_curve_1|[ _(\[]*n?m[)\]]?)?',names[0]):
        raise ValueError('需光谱表头或指定列映射')
    if not re.fullmatch(r'(power|intensity|signal|transmission|功率|强度|透过率|光强)(?:_curve_1|[ _(\[]*(?:dbm?|%|mw)[)\]]?)?',names[1]):
        raise ValueError('未知强度列，请指定列映射')
    unit=next((u for u in ('dBm','dB','mW','%') if u.lower() in names[1]),'a.u.')
    return skip,[1],('单通道',),(unit,)


def scan(root,mapping=None):
    groups, rejected = {}, []
    if not root.is_dir():
        return groups, rejected
    for path in sorted(root.rglob('*.csv'),key=order):
        try:
            with path.open('rb') as f:
                header = f.readline(256).decode('utf-8-sig').strip()
            if mapping:
                if header!=mapping['header'] or header.startswith('MOCK_'):
                    raise ValueError('表头与映射不一致')
                cols=[mapping['x'],mapping['y']]
                labels,units=('单通道',),(mapping['unit'],)
            else:
                first,indices,labels,units=columns(header)
                cols=[first]+[first+i for i in indices]
            data = path.read_bytes()
            from io import BytesIO
            matrix = np.loadtxt(BytesIO(data),skiprows=1,delimiter=',',ndmin=2,usecols=cols)
            if len(matrix)<2 or not np.isfinite(matrix).all():
                raise ValueError('点数或有限性异常')
            x,*signals=matrix.T
            if mapping:
                scale=mapping['scale']
            else:
                heading=next(csv.reader([header]))[first].strip().lower()
                explicit=re.search(r'(nm|m)[)\]]?$',heading)
                scale=(1. if explicit[1]=='nm' else 1e9) if explicit else (1e9 if x.max()<.001 else 1.)
            x=x*scale
            if x.min()<100 or x.max()>10000:
                raise ValueError('波长应为 100～10000 nm，请检查单位和数据列')
            dx = np.diff(x)
            problem = '重复波长' if np.any(dx==0) else '波长逆序' if np.any(dx<0) else ''
            group = path.parent.relative_to(root).as_posix()
            if len(signals)==1:
                group+=f' · 单通道 ({units[0]})'
            schema=str((cols,scale,units)) if mapping else ''
            groups.setdefault(group,[]).append(Source(path,hashlib.sha256(data).hexdigest(),x,tuple(signals),problem,labels,units,schema))
        except (ValueError,OSError,IndexError,csv.Error) as exc:
            rejected.append((path,str(exc)[:100]))
    return groups,rejected
