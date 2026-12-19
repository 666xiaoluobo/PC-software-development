import numpy as np
import pytest
from dipfit import conditions,fit_batch,rank
from spectra import simulate
from analysis_core import COEFF


def test_dip_ranking_and_partial_slopes():
    seq=simulate({'fault':'D3 失谷'})
    for axis in (0,1):
        fits=fit_batch(seq,{},axis,True)
        assert [f.dip for f in fits]==rank(range(4),COEFF,axis)
        for f in fits:
            assert f.slope==pytest.approx(COEFF[f.dip,axis])
            assert f.rms<1e-7 and f.r2==pytest.approx(1)
            assert len(f.x)==sum(bool(len(r[3])) for r in seq)
    with pytest.raises(ValueError,match='共线'):
        fit_batch(simulate({'wave':'斜坡'}),{},0,True)


def test_controlled_experiment():
    known={str(i):(40+i,25) for i in range(6)}
    seq=[(str(i),None,None,np.array([1260,1335,1383,1423])+i*np.array([.1,-.2,-.85,.7]),
          '两法一致' if i!=2 else '定位分歧') for i in range(6)]
    fits=fit_batch(seq,known,0)
    assert [f.dip for f in fits]==[2,3,1,0]
    assert fits[0].slope==pytest.approx(-850)
    assert len(fits[0].x)==5
    assert not any(fits[0].x==42)
    with pytest.raises(ValueError):
        fit_batch(seq,known,1)
    with pytest.raises(ValueError):
        fit_batch(seq,{},0)


def test_condition_matching():
    assert conditions([('a','0','-5'),('b','','')],['a','b'])=={'a':(0,-5)}
    for rows in [[('b','40','20')],[('a','40','20')]*2,[('a','101','0')],
                 [('a','','20')],[('a','40','nan')]]:
        with pytest.raises(ValueError):
            conditions(rows,['a'])
