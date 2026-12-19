from pathlib import Path
from zipfile import ZipFile
import csv
import numpy as np
import pytest
from library import scan
from review import archive_index,experiment,review,N
from analysis_core import COEFF,solve


def test_trial_model():
    base,*faults=experiment()
    assert base.shape==(N,)
    assert np.array_equal(base,next(experiment()))
    assert np.mean(base>20)<.01
    assert np.mean(faults[2]>20)<.05
    assert np.mean(faults[0]>20)>.95
    nominal=np.array([1260,1335,1383,1423])
    shift=COEFF[:4]@[2,1]
    shift[2]+=100
    assert solve(nominal+shift/1000,nominal).rms<20


def test_review_invalid(tmp_path):
    path=tmp_path/'a.csv'
    for key in ('bad','a'*64):
        path.write_text('sha256,group,n\n'+f'{key},L,1\n'*2)
        with pytest.raises(ValueError):
            archive_index(path)
    with pytest.raises(ValueError):
        review({},tmp_path/'out.zip')


def test_local_review(tmp_path):
    root=Path(__file__).resolve().parents[1]
    manifest=root/'02_论文正文/第五章_计算V0.1/manifest.csv'
    if not manifest.exists():
        pytest.skip('需要第五章清单')
    data,_=scan(root/'数据')
    path=tmp_path/'review.zip'
    summary=review(data,path,manifest)
    assert '40 / 40' in summary
    with ZipFile(path) as z:
        def rows(name):
            return list(csv.reader(z.read(name+'.csv').decode('utf-8-sig').splitlines()))[1:]
        audit=rows('逐帧复核')
        assert len(audit)==259 and len({row[2] for row in audit})==243
        assert sum(row[6]=='两法一致' for row in audit)==22
        assert len(rows('同批配对'))==58
        full=rows('全谱检测')
        assert len(full)==259 and sum(r[3]=='检出' for r in full)==235
        assert sum(r[3]=='重复波长' for r in full)==1
        assert sum(int(r[5]) for r in full)==938
        from tracking import Tracks
        loose=[f for seq in data.values() for f in Tracks(seq,{'cfg':{'prominence':.5}}).frames]
        assert sum(map(bool,loose))==258 and sum(map(len,loose))==2190
        assert [int(row[1]) for row in rows('阈值扫描')]==[58,58,58,56,56,56,56,34,19,8]
    with pytest.raises(FileExistsError):
        review(data,path)
