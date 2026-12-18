import pytest
import numpy as np
from records import Store, parse_table, temperatures, fit, offset, export_rows
from analysis_core import COEFF,solve


@pytest.mark.parametrize('n',[1,4])
def test_fit_and_apply(n):
    k=(COEFF[4:] if n==1 else COEFF[:4])*1.05
    design=np.array([[1.,0],[0,1],[1,2],[2,3]])
    fitted,rms=fit(np.column_stack([design,design@k.T]),n)
    np.testing.assert_allclose(fitted,k)
    assert max(rms)<1e-9
    ref=1250.+np.arange(n)*40
    current=ref+k@[2,3]/1000
    out=solve(current,ref,3 if n==1 else None,fitted)
    assert out.rh==pytest.approx(2)
    assert out.temp==pytest.approx(3)


def test_reject_bad_input():
    for points in ([[1,1,2]]*3,[[1,0,2],[0,1,3],[1,2,np.nan]]):
        with pytest.raises(ValueError):
            fit(points,1)
    with pytest.raises(ValueError):
        solve(np.arange(4),np.arange(4),None,np.ones((4,2)))


def test_temperature_file(tmp_path):
    path=tmp_path/'external.csv'
    header=['filename','temp_C']
    export_rows(path,[header,['3.csv',21.5],['1.csv',24.25],['2.csv','']])
    data=temperatures(parse_table(path,header),['1.csv','2.csv','3.csv'])
    assert offset(data,'1.csv','3.csv')==2.75
    assert offset(data,'3.csv','1.csv')==-2.75
    assert offset(data,'3.csv','3.csv')==0
    assert offset(data,'2.csv','3.csv') is None
    assert offset(data,'3.csv','2.csv') is None
    with pytest.raises(FileExistsError):
        export_rows(path,[])
    for rows in [[('a','nan')],[('b','30')],[('a','1'),('a','2')]]:
        with pytest.raises(ValueError):
            temperatures(rows,['a'])


def test_snapshot_reopen(tmp_path):
    db=Store(tmp_path)
    original={'k':[[1,2]]}
    idx=db.add('cal','样品-A','一次',original)
    original['k'][0][0]=4
    db.add('cal','样品-A','二次',original)
    db.add('run','样品-A','四谷',[[1,2]])
    db.db.close()
    db=Store(tmp_path)
    assert db.get(idx)=={'k':[[1,2]]}
    assert len(db.list('cal','样品'))==2
    assert len(db.list('run','四谷'))==1
    assert not db.list('run','模拟')
    db.db.close()
