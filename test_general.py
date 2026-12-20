"""V0.15 experimental variables, channel projection and signed features."""
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest
from library import Source,scan
from variables import variable_rows
from dipfit import response_tracks
from tracking import Tracks


def signals(peak):
    x=np.linspace(1500,1550,1001)
    batch=[]
    for i in range(6):
        y=-25+(1 if peak else -1)*(8+i)*np.exp(-((x-1520-i*.2)/2)**2)
        batch.append(Source(Path(f'{i}.csv'),'test',x,(y,)))
    return batch


@pytest.mark.parametrize('peak',[False,True])
def test_signed_features(peak):
    seq=signals(peak)
    t=Tracks(seq,dict(peak=peak))
    assert t.count==1
    assert Tracks(seq,dict(peak=not peak)).count==0
    for i,frame in enumerate(t.frames):
        d=frame[0]
        assert d.nm==pytest.approx(1520+i*.2,abs=.001)
        assert d.db==pytest.approx(-25+(1 if peak else -1)*(8+i),abs=.005)
    values={f'{i}.csv':-10+2*i for i in range(6)}
    for metric,expected in enumerate([100,.1,.5 if peak else -.5,.5 if peak else -.5]):
        f=response_tracks(t,values,metric)[0]
        assert f.slope==pytest.approx(expected,abs=.001)
        assert f.r2>.999 and f.rms<.001
    assert all(response_tracks(t,values,j) for j in (4,5))
    assert not response_tracks(t,{k:1 for k in values},1)
    filtered=Tracks(seq,dict(peak=peak,use_filtered=True))
    assert filtered.frames[0][0].db!=t.frames[0][0].db
    assert Tracks(seq,filtered.settings()).use_filtered


def test_variable_columns():
    assert variable_rows([['a','应变','με','-500'],['b','应变','με','']],['a','b'])==('应变','με',{'a':-500})
    for bad in ('nan','inf','+inf'):
        with pytest.raises(ValueError):
            variable_rows([['a','x','mm',bad]],['a'])
    with pytest.raises(ValueError):
        variable_rows([['a','X','mm','0'],['a','X','mm','1']],['a'])


@pytest.mark.parametrize('header,body',[
    ('Wavelength,Power','1.50e-6,2\n1.51e-6,3'),
    (',Wavelength,Power','0,1.50e-6,2\n1,1.51e-6,3'),
    ('WL,power','1500,2\n1510,3'),
    ('Wavelength_Curve_1,Power_Curve_1','1500,2\n1510,3')])
def test_old_python_shapes(tmp_path,header,body):
    (tmp_path/'1.csv').write_text(header+'\n'+body)
    batches,bad=scan(tmp_path)
    assert not bad
    r=next(iter(batches.values()))[0]
    assert len(r.traces)==1
    np.testing.assert_allclose(r.x,[1500,1510])
    np.testing.assert_array_equal(r.traces[0],[2,3])


def test_mapped_csv(tmp_path):
    (tmp_path/'1.csv').write_text('I,id,axis\n-23,a,1.51\n-22,b,1.52')
    assert not scan(tmp_path)[0]
    data,bad=scan(tmp_path,dict(header='I,id,axis',x=2,y=0,scale=1000,unit='dBm'))
    r=next(iter(data.values()))[0]
    assert not bad and r.units==('dBm',)
    np.testing.assert_allclose(r.x,[1510,1520])
    np.testing.assert_array_equal(r.traces[0],[-23,-22])


def test_all_channels():
    root=Path(__file__).resolve().parent.parent/'数据'
    if not root.exists():
        pytest.skip('需要本地光谱')
    data,_=scan(root)
    total=0
    for batch in data.values():
        for channel in range(3):
            selected=[replace(r,traces=(r.traces[channel],)) for r in batch]
            for peak in (True,False):
                t=Tracks(selected,dict(peak=peak))
                for r,frame in zip(selected,t.frames):
                    total+=1
                    if r.error:
                        assert not frame
                    for d in frame.values():
                        assert r.x[0]<=d.nm<=r.x[-1] and np.isfinite(d.db)
                        if d.status=='两法一致':
                            # Compare to the fitted vertex, not one raw sample in a noisy window.
                            j=d.index
                            xx=r.x[j-5:j+6]-r.x[j]
                            yy=r.traces[0][j-5:j+6]
                            a,b,c=np.linalg.lstsq(np.vander(xx,3),yy,rcond=None)[0]
                            assert (a<0)==peak
                            np.testing.assert_allclose(d.db,c-b*b/(4*a),atol=1e-8)
                            np.testing.assert_allclose(d.nm,r.x[j]-b/(2*a),atol=1e-8)
    assert total==259*3*2
