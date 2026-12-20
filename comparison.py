"""Identical input and uncertainty model for six pairs and the full MI sensor."""
from itertools import combinations
from quality import assess
import numpy as np
def comparisons(k,shift=None,sigma=10.,limits=None):
    k=np.asarray(k,float)
    if k.shape!=(4,2) or not np.isfinite(k).all() or not np.isfinite(sigma) or sigma<0:
        raise ValueError('需要四行有效系数和非负位移标准差')
    if shift is not None:
        shift=np.asarray(shift,float)
        if shift.shape!=(4,) or not np.isfinite(shift).all():
            raise ValueError('需要四个有效位移')
    rows=[]
    for subset in [*combinations(range(4),2),tuple(range(4))]:
        idx=list(subset)
        group=''.join(str(i+1) for i in idx)
        b=k[idx]
        if np.linalg.matrix_rank(b)<2:
            rows.append([group,*([None]*6),'秩不足'])
            continue
        cond=np.linalg.cond(b*[25.,20.])
        sd=sigma*np.linalg.norm(np.linalg.pinv(b),axis=1)
        h=t=rms=None
        status='仅模型'
        if shift is not None:
            h,t=np.linalg.lstsq(b,shift[idx],rcond=None)[0]
            rms=np.sqrt(np.mean((k@[h,t]-shift)**2))
            status='超跨度' if max(abs(h),abs(t))>50+1e-8 else '试算'
            if status=='试算' and limits and assess(shift-k@[h,t],limits).reason:
                status='残差拦截'
            if status!='试算':
                h=t=None
        rows.append([group,cond,*sd,h,t,rms,status])
    return rows
