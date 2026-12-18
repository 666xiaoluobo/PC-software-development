import csv
from collections import Counter

import pytest
import numpy as np
from spectra import ROOT,scan
from analysis_core import solve,track,PROFILES,guess,locate


def test_solve():
    ref=np.array([1300.,1340.,1380.,1420.])
    z=ref+np.array([-11924,-8453,-8228,-7519])/1000
    for dt in [None,10]:
        out=solve(z,ref,dt)
        np.testing.assert_allclose([out.rh,out.temp,out.rms],[10,10,0],atol=1e-6)
    assert solve([1528-.5802],[1528.],10).rh==pytest.approx(10)
    with pytest.raises(ValueError):
        solve(z[:3],ref[:3])
    with pytest.raises(ValueError):
        solve([1528],[1527])


def test_invalid(tmp_path):
    (tmp_path/'bad.csv').write_text('Wavelength,Power1,Power2\n1,2,3')
    assert len(scan(tmp_path)[1])==1
    x=np.arange(21.)
    for grid,y in [(x,x),(x[::-1],x),(x,x*np.nan),(x,x*0)]:
        assert locate(grid,y,[10],10,5)[1]!='ok'


@pytest.mark.skipif(not (ROOT/'02_论文正文'/'第五章_计算V0.1'/'manifest.csv').exists(),reason='本机研究归档未提供')
def test_local():
    data,skipped=scan(ROOT/'数据')
    assert len(data)==31 and len(skipped)==7
    assert Counter(len(f.x) for seq in data.values() for f in seq)=={1001:186,2001:32,2002:41}
    def rows(name):
        with (ROOT/'02_论文正文'/'第五章_计算V0.1'/(name+'.csv')).open(encoding='utf-8-sig') as f:
            return list(csv.DictReader(f))
    expected={}
    for r in rows('features'):
        if r['width']=='11' and r['smooth']=='5':
            expected.setdefault((r['group'],r['n']),[]).append(float(r['nm']))
    keys={r['sha256']:(r['group'],r['n']) for r in rows('manifest')}
    counts=Counter()
    for folder,items in data.items():
        idx=guess(folder)
        if not idx:
            continue
        for source,(z,state) in zip(items,track(items,list(PROFILES)[idx])):
            counts[state]+=1
            np.testing.assert_allclose(z,expected.get(keys[source.digest],[]),atol=1e-7,rtol=0)
    assert counts=={'两法一致':22,'定位分歧':11,'单法定位':6,'重复波长':1}
