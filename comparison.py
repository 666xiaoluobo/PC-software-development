"""Identical input and uncertainty model for six pairs and the full MI sensor."""
from itertools import combinations
from quality import assess
import numpy as np
from analysis_core import COEFF,locate

HEAD=['组合','尺度化 κ','σRH (%RH)','σT (°C)','ΔRH (%RH)','ΔT (°C)','四谷 RMS (pm)','状态']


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


def inputs(w):
    f=w.seq[w.files.currentRow()]
    if w.sim:
        # Independently locate centers on synthesized spectra instead of using setpoints.
        if f[4]=='D3 失谷':
            return None,'模拟失谷，暂停反演'
        peaks,state=locate(f[1],f[2][0],f[3],6,5)
        if state!='ok':
            return None,'模拟定位失败'
        return (peaks-np.array([1260,1335,1383,1423]))*1000,'模拟谱寻谷 · 相对模型零点'
    if w.ref is not None and w.inapplicable(w.files.currentRow()):
        return None,'台账标注不适用，仅列模型指标'
    if w.ref is None or len(f[3])!=4 or f[4]!='两法一致':
        return None,'请选择两法一致的 MI 四谷帧并设置参考帧'
    return (f[3]-w.seq[w.ref][3])*1000,'原谱试算 · 参考 '+w.seq[w.ref][0]


def evaluate(w,sigma):
    shift,reason=inputs(w)
    k=w.k if w.k is not None and len(w.k)==4 else COEFF[:4]
    if not w.sim and w.profile.currentText()=='LPFG S3':
        reason='S3 单谷不支持双参数对比，仅列 MI 名义模型'
    return comparisons(k,shift,sigma,None if w.sim else w.journal.prefs),reason


def display(row):
    return [v if isinstance(v,str) else '—' if v is None else f'{v:.4g}' for v in row]
