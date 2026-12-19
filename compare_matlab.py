"""Recompute the MATLAB reference on the same local spectra. No MATLAB dependency in the app."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
import subprocess
import numpy as np
from library import scan
from preprocessing import METHODS
from tracking import Tracks
from records import export_rows

BASE=Path(__file__).resolve().parent


def compare(out):
    data,_=scan(BASE.parent/'数据')
    sources=[r for batch in data.values() for r in batch]
    if len(sources)!=259:
        raise ValueError('完整验收需要本地 259 份光谱')
    rows=[['批次','文件','SHA256','网格状态','原脚本谷数','原脚本带内谷数',
           '上位机FFT带内谷数','FFT与脚本相距≤1.5nm的配对数',
           *[s+'候选数' for s in METHODS],*[s+'最大绝对差_dB' for s in (*METHODS,'原脚本FFT')]]]
    stats=[]
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'paths.txt').write_text('\n'.join(str(s.path) for s in sources),encoding='utf8')
        arg="filter_reference('"+root.as_posix().replace("'","''")+"')"
        subprocess.run(['matlab','-wait','-batch',arg],cwd=BASE,check=True,timeout=300)
        with (root/'filters.bin').open('rb') as fh:
            for name,batch in data.items():
                variants=[Tracks(batch,dict(process=dict(method=m))) for m in range(len(METHODS))]
                roi=Tracks(batch,dict(process=dict(method=2,band=[1400,1550])))
                for i,r in enumerate(batch):
                    seq,n,count=np.fromfile(fh,'<f8',3).astype(int)
                    assert seq==len(rows) and len(r.x)==n
                    ref=np.fromfile(fh,'<f8',6*n).reshape(6,n)
                    peaks=np.fromfile(fh,'<f8',count)
                    assert len(peaks)==count and np.allclose(ref[0],r.traces[0],atol=1e-10,rtol=0)
                    record=[name,r.path.name,r.digest,r.error or '有效']
                    if r.error:
                        rows.append(record+['']*(len(rows[0])-len(record)))
                        continue
                    z=np.fft.fft(r.traces[0])
                    z[59:n-60]=0
                    curves=[v.filtered[i] for v in variants]+[np.fft.ifft(z).real]
                    error=np.max(np.abs(ref-np.array(curves)),axis=1)
                    if not np.all(error<1e-9):
                        raise ValueError(f'{r.path.name} MATLAB 差异 {error}')
                    band=peaks[(peaks>=1400)&(peaks<=1550)]
                    selected=[d.nm for d in roi.frames[i].values()]
                    assert all(1400-1e-9<=v<=1550+1e-9 for v in selected)
                    pos=[d.nm for d in variants[2].frames[i].values()]
                    # One MATLAB minimum can match at most one full-spectrum FFT candidate.
                    unused=list(peaks)
                    hits=0
                    for v in sorted(pos):
                        while unused and unused[0]<v-1.5:
                            unused.pop(0)
                        if unused and unused[0]<=v+1.5:
                            hits+=1
                            unused.pop(0)
                    vals=[count,len(band),len(selected),hits,*[len(v.frames[i]) for v in variants],*error]
                    stats.append(vals)
                    rows.append(record+vals)
            assert not fh.read(1)
    a=np.array(stats)
    export_rows(out/'MATLAB逐帧对照.csv',rows)
    text=[f'处理 {len(sources)} 帧，有效 {len(a)} 帧，异常网格 {len(sources)-len(a)} 帧。',
          f'原脚本 FFT 后宽度大于 10 点，共 {int(a[:,0].sum())} 个候选。上位机 FFT 与其在全波段 1.5 nm 内一对一匹配 {int(a[:,3].sum())} 对。',
          f'1400～1550 nm 内原脚本 {int(a[:,1].sum())} 个，上位机 FFT {int(a[:,2].sum())} 个。',
          '仅比较滤波数值、候选数量与位置接近度，未提供逐谷真值。']
    for i,method in enumerate(METHODS):
        text.append(f'{method} 检出 {np.count_nonzero(a[:,4+i])} 帧，候选 {int(a[:,4+i].sum())} 个，最大滤波差 {max(a[:,9+i]):.3g} dB。')
    text.append(f'原脚本非对称 FFT 独立复现最大差 {max(a[:,-1]):.3g} dB。')
    (out/'MATLAB对照.md').write_text('\n\n'.join(text),encoding='utf-8')
    print('\n'.join(text))


if __name__=='__main__':
    folder=BASE/'local'/datetime.now().strftime('matlab-%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)
    print(folder,flush=True)
    compare(folder)
