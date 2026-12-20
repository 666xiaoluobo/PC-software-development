"""Batch sensitivity from known conditions, independent of inverse estimates."""
from dataclasses import dataclass
import numpy as np

HEAD=['文件名','RH_%','T_C']


def conditions(rows,names):
    known={}
    seen=set()
    for name,h,t in rows:
        if name not in names or name in seen:
            raise ValueError('文件名重复或不匹配 '+name)
        seen.add(name)
        if not h.strip() and not t.strip():
            continue
        try:
            h,t=float(h),float(t)
        except ValueError:
            raise ValueError(name+' 请同时填写湿度与温度，或同时留空') from None
        if not 0<=h<=100 or not np.isfinite(t) or t < -273.15:
            raise ValueError(name+' 工况超出有效范围')
        known[name]=(h,t)
    return known


@dataclass
class Fit:
    dip: int
    x: np.ndarray
    y: np.ndarray
    slope: float
    intercept: float
    r2: float | None
    rms: float


def fit_batch(seq,known,axis,simulation=False,metric=0):
    """Center and scale both predictors. Display partial response at mean nuisance input."""
    points=[]
    for row in seq:
        if not len(row[3]):
            continue
        if simulation:
            points.append((row[5:7],row[3]))
        elif row[4]=='两法一致' and row[0] in known:
            points.append((known[row[0]],row[3]))
    if len(points)<3:
        raise ValueError('需至少 3 帧有效谷位及对应工况')
    a,b=zip(*points)
    inputs=np.asarray(a,dtype=float)
    x=inputs[:,axis]
    if len(np.unique(x))<3:
        raise ValueError('拟合轴至少需要 3 个不同工况值')
    other=inputs[:,1-axis]
    joint=np.ptp(other)>0
    predictors=inputs[:,[axis,1-axis] if joint else [axis]]
    scale=predictors.std(axis=0)
    normalized=(predictors-predictors.mean(axis=0))/scale
    design=np.column_stack((np.ones(len(x)),normalized))
    if len(x)<=design.shape[1] or np.linalg.cond(design)>1e6:
        raise ValueError('工况点太少或温湿度共线，无法区分灵敏度')
    z=np.asarray(b,dtype=float)
    if metric not in (0,1,2):
        raise ValueError('未知响应量')
    centered=(z-z.mean(axis=0))*(1000 if metric==0 else 1)
    beta=np.linalg.lstsq(design,centered,rcond=None)[0]
    adjusted=centered-normalized[:,1,None]*beta[2] if joint else centered
    if metric:
        adjusted=adjusted+z.mean(axis=0)
    results=[]
    for k,y in enumerate(adjusted.T):
        slope=beta[1,k]/scale[0]
        intercept=y.mean()-slope*x.mean()
        residual=y-(slope*x+intercept)
        total=np.sum((y-y.mean())**2)
        r2=1-float(residual@residual)/total if total>1e-16 else None
        results.append(Fit(k,x,y,slope,intercept,r2,np.sqrt(np.mean(residual**2))))
    return sorted(results,key=lambda f:-abs(f.slope))


def rank(dips,coeff,axis):
    return sorted(dips,key=lambda k:-abs(coeff[k,axis]))


def fit_tracks(tracks,known,axis,metric=0):
    """Each P track gets its own eligible samples, independent of other missing dips."""
    results=[]
    for k in range(tracks.count):
        samples=[(s.path.name,None,None,[f[k].db if metric==2 else f[k].nm],f[k].status)
                 for s,f in zip(tracks.sources,tracks.frames) if k in f]
        try:
            fit=fit_batch(samples,known,axis,metric=metric)[0]
        except ValueError:
            continue
        fit.dip=k
        results.append(fit)
    return sorted(results,key=lambda f:-abs(f.slope))


def response_tracks(tracks,values,metric):
    """Independent linear fits. Missing features never become zeros."""
    results=[]
    for key in range(tracks.count):
        samples=[]
        for src,frame in zip(tracks.sources,tracks.frames):
            d=frame.get(key)
            if not d or d.status!='两法一致' or src.path.name not in values:
                continue
            if metric>=4 and d.manual:
                continue
            y=(d.nm,d.nm,d.db,d.db,d.width,d.prominence)[metric]
            samples.append((values[src.path.name],y))
        if len({x for x,_ in samples})<3:
            continue
        x,y=np.array(samples,dtype=float).T
        if metric in (0,3):
            y=(y-y.mean())*(1000 if metric==0 else 1)
        dx=x-x.mean()
        dy=y-y.mean()
        slope=(dx@dy)/(dx@dx)
        error=dy-slope*dx
        total=dy@dy
        results.append(Fit(key,x,y,slope,y.mean()-slope*x.mean(),
                           float(1-(error@error)/total) if total>1e-16 else None,
                           np.sqrt(np.mean(error**2))))
    return sorted(results,key=lambda f:-abs(f.slope))
