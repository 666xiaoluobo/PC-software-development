"""Full-spectrum candidate tracks. P identifiers never imply calibrated D channels."""
from dataclasses import dataclass,asdict
import numpy as np
from analysis_core import locate
from preprocessing import filtered,validate,DEFAULT,description

AUTO='通用分析'
DEFAULTS=dict(smooth=11,prominence=2.,spacing=15.,span=27.,width=0.6,jump=12.,gap=2)


@dataclass(frozen=True)
class Dip:
    nm: float
    db: float
    prominence: float
    width: float
    index: int
    half: float
    status: str
    manual: bool=False


def options(values):
    cfg={**DEFAULTS,**values}
    if (set(cfg)!=set(DEFAULTS) or not all(np.isfinite(v) and v>=0 for v in cfg.values())
        or type(cfg['smooth'])!=int or not 1<=cfg['smooth']<=101 or cfg['smooth']%2!=1
        or type(cfg['gap'])!=int or cfg['gap']>50 or min(cfg[k] for k in ('spacing','span','jump'))<=0):
        raise ValueError('平滑点数须为 1～101 的奇数，间距、搜索半宽与最大位移须为正')
    return cfg


def detect(source,cfg,picks=(),smooth=None,band=None,peak=False,use_filtered=False):
    if source.error:
        return []
    x=source.x
    y=source.traces[0]
    if len(x)<3 or np.any(np.diff(x)<=0) or not np.isfinite([x,y]).all():
        return []
    if smooth is None:
        smooth=filtered(x,y,cfg['smooth'],DEFAULT)
    if use_filtered:
        y=smooth
    if peak:
        y,smooth=-y,-smooth
    lo,hi=band or (x[0],x[-1])
    minima=np.flatnonzero((smooth[1:-1]<smooth[:-2])&(smooth[1:-1]<=smooth[2:]))+1
    candidates=[]
    for i in minima:
        if not lo-1e-9<=x[i]<=hi+1e-9:
            continue
        a=x.searchsorted(x[i]-cfg['span']-1e-9)
        b=x.searchsorted(x[i]+cfg['span']+1e-9,side='right')
        sides=(smooth[a:i+1][::-1],smooth[i:b])
        def rise(v):
            lower=np.flatnonzero(v<v[0])
            return v[:lower[0] if len(lower) else len(v)].max()-v[0]
        prom=min(map(rise,sides))
        if prom<=0 or prom<cfg['prominence']:
            continue
        left,right=(np.flatnonzero(v>=v[0]+prom/2)[0] for v in sides)
        width=x[i+right]-x[i-left]
        if width>=cfg['width']:
            candidates.append((int(i),float(prom),float(width),False))
    chosen=[]
    for pos in picks:
        if not x[0]<=pos<=x[-1]:
            raise ValueError('人工选择超出波长范围')
        if not lo<=pos<=hi:
            continue
        j=int(np.argmin(abs(x-pos)))
        if not any(j==r[0] for r in chosen):
            chosen.append((j,0.,0.,True))
    for item in sorted(candidates,key=lambda r:-r[1]):
        if all(abs(x[item[0]]-x[j])>=cfg['spacing'] for j,*_ in chosen):
            chosen.append(item)
    chosen.sort()
    result=[]
    for k,(i,prom,width,manual) in enumerate(chosen):
        center=x[i]
        neighbors=[abs(center-x[chosen[t][0]]) for t in (k-1,k+1) if 0<=t<len(chosen)]
        half=min([cfg['span'],max(3.,width*.65) if not manual else 3.]+[.48*d for d in neighbors])
        # Check each dip independently with the original 1/5-point and 11-sample fits.
        detail=[]
        five,state=locate(x,y,[center],half,5,detail)
        raw,_=locate(x,y,[center],half,1)
        if five:
            idx=detail[0][2]
            v=float(five[0])
            poly=np.polyfit(x[idx-5:idx+6]-x[idx],y[idx-5:idx+6],2)
            power=float(np.polyval(poly,v-x[idx]))
            quality=('两法一致' if abs(raw[0]-v)<=np.median(np.diff(x))+1e-10 else '定位分歧') if raw else '单法定位'
        else:
            idx,v,power=i,float(center),float(y[i])
            quality='粗定位 · '+dict(edge='边界',short='点数不足',curvature='曲率',vertex='顶点越界').get(state,state)
        if not lo-1e-9<=v<=hi+1e-9:
            continue
        result.append(Dip(v,-power if peak else power,prom,width,int(idx),float(half),quality,manual))
    return result


def assign(active,dips,jump):
    """Monotone one-to-one assignment. Maximize matches, then minimize displacement."""
    keys=sorted(active,key=active.get)
    n,m=len(keys),len(dips)
    cost=np.zeros((n+1,m+1))
    path=np.zeros((n+1,m+1),dtype=np.uint8)
    reward=(min(n,m)+1)*jump
    for a,key in enumerate(keys,1):
        pos=active[key]
        gate=min([jump]+[.49*abs(pos-active[keys[t]]) for t in (a-2,a) if 0<=t<n])
        for b,d in enumerate(dips,1):
            distance=abs(d.nm-pos)
            best,step=min((cost[a-1,b],1),(cost[a,b-1],2))
            if distance<=gate and cost[a-1,b-1]+distance-reward<best:
                best,step=cost[a-1,b-1]+distance-reward,3
            cost[a,b],path[a,b]=best,step
    matches={}
    while n and m:
        step=path[n,m]
        if step==3:
            matches[m-1]=keys[n-1]
        n-=int(step!=2)
        m-=int(step!=1)
    return matches


class Tracks:
    def __init__(self,sources,settings=None):
        self.sources=sources
        settings=settings or {}
        self.peak=bool(settings.get('peak',False))
        self.use_filtered=bool(settings.get('use_filtered',False))
        self.cfg=options(settings.get('cfg',{}))
        self.process=validate(settings.get('process'),self.cfg['smooth'])
        self.label=description(self.process,self.cfg['smooth'])
        self.filtered=[]
        self.picks=settings.get('picks',{})
        self.mapping=list(settings.get('mapping',[]))
        self.frames=[]
        self.count=0
        last={}
        for j,source in enumerate(sources):
            try:
                curve=None if source.error else filtered(source.x,source.traces[0],self.cfg['smooth'],self.process)
            except ValueError:
                curve=None
            self.filtered.append(curve)
            dots=detect(source,self.cfg,self.picks.get(str(j),[]),curve,self.process['band'],self.peak,self.use_filtered) if curve is not None else []
            active={k:v for k,(t,v) in last.items() if j-t<=self.cfg['gap']+1}
            matches=assign(active,dots,self.cfg['jump'])
            frame={}
            for i,d in enumerate(dots):
                if i not in matches:
                    matches[i]=self.count
                    self.count+=1
                k=matches[i]
                frame[k]=d
                last[k]=(j,d.nm)
            self.frames.append(frame)
        if self.mapping:
            if len(self.mapping)!=4 or len(set(self.mapping))!=4 or not set(self.mapping)<=set(range(self.count)):
                raise ValueError('请选择四个不同的有效轨迹')
            if not any(self.mapped(f)[1]=='两法一致' for f in self.frames):
                raise ValueError('所选四谷没有同时通过双方法且按波长递增的帧，请核对映射')

    def settings(self):
        settings=dict(cfg=self.cfg,mapping=self.mapping,picks=self.picks)
        if self.peak:
            settings['peak']=True
        if self.use_filtered:
            settings['use_filtered']=True
        if self.process!=DEFAULT:
            settings['process']=self.process
        return settings

    def mapped(self,frame):
        empty=np.array([])
        if not self.mapping:
            return empty,'全谱跟踪' if frame else ('未检出候选峰' if self.peak else '未检出候选谷')
        if any(k not in frame for k in self.mapping):
            return empty,'映射缺谷'
        peaks=[frame[k] for k in self.mapping]
        if any(d.status!='两法一致' for d in peaks):
            return empty,'映射谷待核实'
        values=np.array([d.nm for d in peaks])
        if np.any(np.diff(values)<=0):
            return empty,'映射顺序异常'
        return values,'两法一致'

    def sequence(self):
        return [(s.path.name,s.x,s.traces,z,s.error or (status if curve is not None else "FFT 网格异常"))
                for s,f,curve in zip(self.sources,self.frames,self.filtered) for z,status in [self.mapped(f)]]

    def detail(self,i):
        return {f'P{k+1}':asdict(d) for k,d in self.frames[i].items()}
