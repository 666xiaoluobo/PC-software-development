import numpy as np
import pytest
from preprocessing import filtered,validate
from tracking import Tracks
from test_tracking import spectrum
from dipfit import fit_batch


@pytest.mark.parametrize('n',[100,101])
def test_fft_cutoff(n):
    x=np.arange(n)
    slow=2+np.sin(2*np.pi*x*5/n)
    y=slow+np.cos(2*np.pi*x*6/n)
    np.testing.assert_allclose(filtered(x,y,11,dict(method=2,bins=5)),slow,atol=1e-12)
    x[1]=0
    with pytest.raises(ValueError):
        filtered(x,y,11,dict(method=2,bins=5))


def test_window_methods():
    x=np.arange(31.)
    y=x**2
    np.testing.assert_allclose(filtered(x,y,11,dict(method=3))[5:-5],y[5:-5])
    y[:]=0
    y[15]=11
    assert not filtered(x,y,11,dict(method=4)).any()
    assert filtered(x,y,11,dict(method=1))[15]==1
    assert filtered(x,y,11,dict(method=0))[15]==11


@pytest.mark.parametrize('values',[dict(method=5),dict(bins=0),dict(method=3),dict(band=[5,4])])
def test_invalid(values):
    with pytest.raises(ValueError):
        validate(values,3)


def test_band_and_restore():
    src=spectrum([1250,1300,1350])
    assert 'process' not in Tracks([src]).settings()
    cfg=dict(process=dict(method=3,band=[1290,1310]),picks={'0':[1250]})
    t=Tracks([src],cfg)
    assert t.count==1 and t.frames[0][0].nm==pytest.approx(1300)
    assert Tracks([src],t.settings()).process==t.process
    assert Tracks([src],dict(process=dict(band=[1400,1410]))).count==0
    src.error='bad'
    assert Tracks([src],cfg).filtered==[None]


@pytest.mark.parametrize('metric,scale',[(0,1000),(1,1),(2,1)])
def test_response(metric,scale):
    base=-10 if metric==2 else 1500
    seq=[('',None,None,[base+.1*h-.4*t],None,h,t) for h,t in [(30,20),(40,25),(50,21),(60,21)]]
    f=fit_batch(seq,{},0,True,metric)[0]
    assert f.slope==pytest.approx(scale*.1)
    assert f.rms<1e-8
    assert f.y.mean()==pytest.approx(base+4.5-.4*21.75 if metric else 0,abs=1e-8)
