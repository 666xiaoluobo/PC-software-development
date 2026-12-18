"""Read-only directory adapter. No automatic channel substitution."""
import hashlib
import re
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


def order(path):
    return [int(s) if s.isdigit() else s.casefold() for s in re.split(r'(\d+)',str(path))]


def scan(root):
    groups, rejected = {}, []
    if not root.is_dir():
        return groups, rejected
    for path in sorted(root.rglob('*.csv'),key=order):
        try:
            with path.open('rb') as f:
                header = f.readline(256).decode('utf-8-sig').strip()
            if header != 'Wavelength,Power1,Power2,Power3':
                raise ValueError('非四列光谱')
            data = path.read_bytes()
            from io import BytesIO
            matrix = np.loadtxt(BytesIO(data),skiprows=1,delimiter=',',ndmin=2)
            if matrix.shape[1]!=4 or len(matrix)<2 or not np.isfinite(matrix).all():
                raise ValueError('点数、列数或有限性异常')
            x,a,b,c = matrix.T
            x = x*1e9
            if x.min()<100 or x.max()>10000:
                raise ValueError('请核对波长单位，要求 m')
            dx = np.diff(x)
            problem = '重复波长' if np.any(dx==0) else '波长逆序' if np.any(dx<0) else ''
            group = path.parent.relative_to(root).as_posix()
            groups.setdefault(group,[]).append(Source(path,hashlib.sha256(data).hexdigest(),x,(c,a,b),problem))
        except (ValueError,OSError) as exc:
            rejected.append((path,str(exc)[:100]))
    return groups,rejected
