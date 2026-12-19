"""Offline review. Never changes calibration, catalogue or alarm settings."""
import csv
import io
import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from analysis_core import VERSION,COEFF,PROFILES,guess,solve
from spectra import prepare
from tracking import Tracks

LIMITS=(5,10,15,20,30,50,100,500,1000,2000)
SEED=20261219
N=10000


def archive_index(path):
    index={}
    if path:
        with Path(path).open(encoding='utf-8-sig',newline='') as stream:
            for row in csv.DictReader(stream):
                key=row['sha256'].strip().lower()
                if not re.fullmatch('[0-9a-f]{64}',key) or key in index:
                    raise ValueError('清单摘要无效或重复')
                index[key]=row['group']+' / '+row['n']
        if not index:
            raise ValueError('清单为空')
    return index


def experiment():
    # Columns are paired trials. The nominal shift is removed by least squares.
    k=COEFF[:4]
    rng=np.random.default_rng(SEED)
    baseline=rng.normal(0,10,(4,N))
    perturb=np.zeros_like(baseline)
    perturb[:]=rng.choice([-100.,100.],size=N)
    def rms(y):
        err=y-k@np.linalg.lstsq(k,y,rcond=None)[0]
        return np.sqrt(np.mean(err**2,axis=0))
    yield rms(baseline)
    for i in range(4):
        trial=baseline.copy()
        trial[i]+=perturb[i]
        yield rms(trial)


def review(data,path,manifest=None):
    index=archive_index(manifest)
    counts=Counter(r.digest for seq in data.values() for r in seq)
    if not counts:
        raise ValueError('请先加载光谱目录')
    audit=[['批次','文件','SHA256','同摘要份数','清单组 / 序号','模板','定位状态','五点谷数','论文对照线索']]
    pairs=[['批次','参考文件','对照文件','名义ΔRH (%RH)','名义ΔT (℃)','RMS (pm)','任一绝对变化量超过50']]
    full=[['批次','文件','SHA256','全谱状态','候选谷数','两法一致谷数','轨迹与波长_nm']]
    states=Counter()
    stats=[['批次','配对数','P50 (pm)','P90 (pm)','P95 (pm)','最大 (pm)']]
    for group,seq in data.items():
        tracks=Tracks(seq)
        for r,frame in zip(seq,tracks.frames):
            full.append([group,r.path.name,r.digest,r.error or ('检出' if frame else '无候选'),len(frame),
                         sum(d.status=='两法一致' for d in frame.values()),
                         ' / '.join(f'P{k+1} {d.nm:.5f}' for k,d in frame.items())])
        idx=guess(group)
        profile=list(PROFILES)[idx]
        good=[]
        for source,(name,_,_,z,status) in zip(seq,prepare(seq,profile)):
            digest=source.digest
            hint=('MI 图4、7' if idx in (1,2,3) else 'LPFG 图5、7' if idx==4 else '未对应')
            audit.append([group,name,digest,counts[digest],index.get(digest,'未匹配' if index else '未提供'),
                          profile,status,len(z),hint])
            states[status]+=1
            if status=='两法一致' and len(z)==4:
                good.append((name,z,digest))
        values=[]
        for (a,x,da),(b,y,db) in combinations(good,2):
            if da==db:
                continue
            result=solve(y,x)
            values.append(result.rms)
            pairs.append([group,a,b,result.rh,result.temp,result.rms,int(max(abs(result.rh),abs(result.temp))>50)])
        if idx in (1,2,3):
            stats.append([group,len(values),*(np.percentile(values,[50,90,95,100]) if values else ['']*4)])
    observed=np.array([row[5] for row in pairs[1:]])
    trials=list(experiment())
    sweep=[['RMS限值 (pm)','实谱超限对数','实谱超限率 (%)','模拟误报率 (%)',*[f'D{i}模拟检出率 (%)' for i in range(1,5)]]]
    for limit in LIMITS:
        sweep.append([limit,int(sum(observed>limit)),100*np.mean(observed>limit) if len(observed) else '',
                      *[round(100*np.mean(v>limit),3) for v in trials]])
    summary=(f'V{VERSION} · {len(data)} 批 / {len(audit)-1} 份 / {len(counts)} 个摘要\n'
             + (f'清单匹配 {len(index.keys() & counts.keys())} / {len(index)} 个摘要' if index else '未提供对照清单')
             + f'，两法一致 {states["两法一致"]} 份，MI 有效配对 {len(observed)} 对')
    summary+=f'\n全谱独立检出 {sum(bool(row[4]) for row in full[1:])} 帧，共 {sum(row[4] for row in full[1:])} 个候选谷'
    notes=f"""{summary}
全谱检测使用默认参数，不含人工中心或通道映射。逐帧复核保留原固定模板作为对照。\n按加载时的文件摘要核对内容。目录推测的模板和论文图号仅为线索，不代表已知温湿度、膜层或工况。
MI 图4、7 和 LPFG 图5、7 为名义系数来源，S3 配对为假设。未使用自定义标定。
同批两法一致的 MI 文件按回放顺序两两配对，跳过同摘要对。不同对可共享帧，不独立。
绝对变化量超过 50 %RH 或 50 ℃ 另标，仍纳入分布。实谱超限不能解释为误报或测量精度。
模拟采用种子 {SEED}，{N} 组独立高斯波移噪声（标准差 10 pm），逐谷叠加随机正负 100 pm。
同一组噪声及符号用于四个故障场景。四谷最小二乘残差 RMS 严格大于限值视为超限。
仅评价 RMS，不含峰值门限、失谷和跟踪误差，不改变软件设置。模拟检出率不能外推到设备。
"""
    with ZipFile(path,'x',ZIP_DEFLATED) as target:
        target.writestr('说明.txt',notes.encode('utf-8-sig'))
        for label,rows in [('逐帧复核',audit),('全谱检测',full),('同批配对',pairs),('残差分布',stats),('阈值扫描',sweep)]:
            buf=io.StringIO(newline='')
            writer=csv.writer(buf)
            for row in rows:
                writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])
            target.writestr(label+'.csv',buf.getvalue().encode('utf-8-sig'))
    return summary
