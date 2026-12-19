import csv
from types import SimpleNamespace
from zipfile import ZipFile
import numpy as np
import pytest
from records import Store,parse_table
from catalog import Register,HEAD
from quality import assess
from comparison import comparisons
from analysis_core import COEFF
from evidence import package,digest


def test_limits():
    d=assess([0.,0.,-20.,0.],{'gate_rms':10,'gate_peak':20})
    assert d.rms==10 and d.largest==2 and not d.reason
    assert 'D3' in assess(d.residuals,{'gate_peak':19}).reason
    assert 'RMS' in assess(d.residuals,{'gate_rms':9}).reason
    assert not assess(d.residuals,{}).reason
    with pytest.raises(ValueError):
        assess([0,0,0,np.nan],{})


def test_pair_diagnostics():
    row=comparisons(COEFF[:4],[0,0,0,20],limits={'gate_peak':10})[0]
    assert row[-1]=='残差拦截' and row[4:7]==[None,None,10]


def test_record_validation(tmp_path):
    db=Store(tmp_path)
    r=Register(db.db)
    source=SimpleNamespace(path=tmp_path/'1.csv',digest='sample')
    r.load({'MI':[source]})
    key=next(iter(r.items))
    assert r.get(key)[3]=='待核实'
    info=('A','恒温','2025-01-01','已核实适用','fixture')
    r.update([key+info])
    for wrong in [('A','','2025-13-01','待核实',''),('A','','','不适用','')]:
        with pytest.raises(ValueError):
            r.update([key+wrong])
    with pytest.raises(ValueError):
        r.update([key+info,key+info])
    r.export(tmp_path/'台账.csv')
    other=Register(db.db)
    other.load({'MI':[source]})
    assert other.get(key)==info
    source.digest='different'
    other.load({'MI':[source]})
    assert other.get(next(iter(other.items)))[3]=='待核实'
    with pytest.raises(ValueError):
        other.update(parse_table(tmp_path/'台账.csv',HEAD))
    db.db.close()


def test_archive(tmp_path):
    file=tmp_path/'source.txt'
    file.write_bytes(b'data')
    out=tmp_path/'verify.zip'
    package(out,{'source.txt':file},'check')
    with ZipFile(out) as z:
        for line in z.read('SHA256.txt').decode().splitlines():
            value,name=line.split('  ',1)
            assert value==digest(z.read(name))
    with pytest.raises(FileExistsError):
        package(out,{},'')
