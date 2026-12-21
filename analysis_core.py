"""Chapter 5 methods. All input wavelengths in nm. No implicit calibration."""
from dataclasses import dataclass
import numpy as np

VERSION = '0.15.1'
COEFF = np.array([[-837.7,-354.7],[-591.7,-253.6],[-590.6,-232.2],[-529.2,-222.7],[-128.2,70.18]])
PROFILES = {
    '仅回放': ([],0),
    'MI 厚膜升湿': ([1260,1335,1383,1423],16),
    'MI 厚膜降湿': ([1280,1352,1394,1431],16),
    'MI 薄膜湿度': ([1306,1341,1373,1401],11),
    'LPFG S3': ([1528],10),
}
SUFFIX = ('','厚sio2/湿度-上升','厚sio2/湿度-下降','薄sio2/湿度','明胶长周期温湿度/湿度/0.15_195_6.9nm_1500-1550_5')


def guess(folder):
    return next((i for i,s in enumerate(SUFFIX) if i and folder.endswith(s)),0)


def locate(x,y,seeds,half,smooth,details=None):
    if len(x)<11 or len(x)!=len(y) or not np.isfinite([x,y]).all() or np.any(np.diff(x)<=0):
        return [],'grid'
    score = np.convolve(y,np.ones(smooth)/smooth,mode='same')
    result = []
    for seed in seeds:
        mask = np.flatnonzero(np.abs(x-seed)<=half)
        if len(mask)<11:
            return [],'short'
        idx = mask[np.argmin(score[mask])]
        if idx-5<mask[0] or idx+5>mask[-1]:
            return [],'edge'
        window = slice(idx-5,idx+6)
        u = x[window]-x[idx]
        a,b,_ = np.polyfit(u,y[window],2)
        if a<=0:
            return [],'curvature'
        offset = -b/(2*a)
        if not u[0]<=offset<=u[-1]:
            return [],'vertex'
        if details is not None:
            details.append((float(seed),half,idx))
        result.append(x[idx]+offset)
    if np.any(np.diff(result)<=0):
        return [],'order'
    return np.array(result),'ok'


def track(sources,profile,windows=None):
    seeds,half = PROFILES[profile]
    previous = {1:seeds,5:seeds}
    for source in sources:
        detail=[]
        if windows is not None:
            windows.append(detail)
        if source.error or not seeds:
            yield np.array([]),source.error or '仅回放'
            continue
        both = {}
        for smooth in previous:
            peaks,status = locate(source.x,source.traces[0],previous[smooth],half,smooth,detail if smooth==5 else None)
            if status=='ok':
                previous[smooth]=peaks
                both[smooth]=peaks
        if 5 not in both:
            yield np.array([]),'失谷 · '+status
        elif 1 not in both:
            yield both[5],'单法定位'
        else:
            delta = np.max(np.abs(both[1]-both[5]))
            step = np.median(np.diff(source.x))
            yield both[5],'两法一致' if delta<=step+1e-10 else '定位分歧'


@dataclass
class Result:
    rh: float
    temp: float
    rms: float
    raw: float


def solve(current,reference,dt=None,coeff=None):
    v,ref = np.asarray(current),np.asarray(reference)
    if v.shape!=ref.shape or v.shape not in [(1,),(4,)] or not np.isfinite([v,ref]).all():
        raise ValueError('输入要求一谷或四谷，且与参考一致')
    if np.any(np.diff(v)<=0) or np.any(np.diff(ref)<=0):
        raise ValueError('波谷次序错误')
    k = COEFF[:4] if len(v)==4 else COEFF[4:]
    if coeff is not None:
        from records import check_matrix
        k = check_matrix(coeff,len(v))
    shift = (v-ref)*1000
    h = k[:,0]
    raw = h@shift/(h@h)
    if dt is None:
        if len(v)!=4:
            raise ValueError('四谷反演要求全部四谷')
        rh,dt = np.linalg.lstsq(k,shift,rcond=None)[0]
    else:
        if not np.isfinite(dt):
            raise ValueError('温差无效')
        rh = h@(shift-k[:,1]*dt)/(h@h)
    rms = np.sqrt(np.mean((shift-k@[rh,dt])**2))
    return Result(rh,dt,rms,raw)
