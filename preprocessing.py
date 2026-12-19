"""Filter C for candidate detection only. All values and widths are explicit."""
import numpy as np

METHODS=('原谱','移动平均','FFT 低通','SG 平滑','中值滤波')
DEFAULT=dict(method=1,bins=60,band=None)


def validate(values,window):
    cfg={**DEFAULT,**(values or {})}
    if type(cfg['method'])!=int or cfg['method'] not in range(len(METHODS)):
        raise ValueError('未知滤波方式')
    if type(cfg['bins'])!=int or not 1<=cfg['bins']<=10000:
        raise ValueError('FFT 截止频点应在 1～10000 之间')
    if cfg['method']==3 and window<5:
        raise ValueError('SG 二次平滑至少需要 5 个点')
    if cfg['band'] is not None:
        lo,hi=cfg['band']
        if not (np.isfinite([lo,hi]).all() and 0<lo<hi):
            raise ValueError('请输入有效的起止波长，终点须大于起点')
        cfg['band']=[float(lo),float(hi)]
    return cfg


def filtered(x,y,window,cfg):
    method=cfg['method']
    if method==0:
        return y.copy()
    if method==2:
        dx=np.diff(x)
        if len(dx)==0 or dx.min()<=0 or not np.allclose(dx,dx[0],rtol=1e-5,atol=1e-8):
            raise ValueError('FFT 需要等间隔递增波长')
        z=np.fft.rfft(y)
        z[cfg['bins']+1:]=0
        return np.fft.irfft(z,n=len(y))
    h=window//2
    padded=np.pad(y,h,mode='edge')
    if method==4:
        return np.median(np.lib.stride_tricks.sliding_window_view(padded,window),axis=1)
    if method==3:
        # Local quadratic regression, evaluated at the center of each window.
        weights=np.linalg.pinv(np.vander(np.arange(-h,h+1,dtype=float),3,increasing=True))[0]
    else:
        weights=np.ones(window)/window
    return np.convolve(padded,weights,mode='valid')


def description(cfg,window):
    name=METHODS[cfg['method']]
    if cfg['method']==2:
        name+=f" k≤{cfg['bins']}"
    elif cfg['method']:
        name+=f' {window} 点'
    if cfg['band']:
        name+=' · %g–%g nm'%tuple(cfg['band'])
    return name
