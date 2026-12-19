from types import SimpleNamespace
import numpy as np
import pytest
from analysis_core import solve
from tracking import Tracks,detect,DEFAULTS,options
from dipfit import fit_tracks


def spectrum(centers,name='a'):
    x=np.arange(1200,1500,.1)
    y=-5-sum(10*np.exp(-((x-v)/3)**2) for v in centers) if centers else np.full(len(x),-5.)
    return SimpleNamespace(path=SimpleNamespace(name=name),x=x,traces=[y],error='')


def test_gap_new_track_recovery():
    t=Tracks([spectrum(z) for z in [[1250,1300,1350],[1252,1351,1410],[1253,1303,1352,1411]]])
    assert list(t.frames[0])==[0,1,2]
    assert list(t.frames[1])==[0,2,3]
    assert list(t.frames[2])==[0,1,2,3]
    assert t.frames[2][1].nm==pytest.approx(1303,abs=.01)
    expired=Tracks([spectrum([1300]),spectrum([]),spectrum([1300])],dict(cfg=dict(gap=0)))
    assert list(expired.frames[-1])==[1]


def test_controls_manual_and_grid():
    with pytest.raises(ValueError):
        options({'smooth':4})
    with pytest.raises(ValueError):
        options({'jump':0})
    source=spectrum([1250,1300])
    assert len(detect(source,DEFAULTS))==2
    assert not detect(source,options(dict(prominence=15)))
    manual=Tracks([source],dict(picks={'0':[1300.]},cfg={'prominence':15}))
    assert manual.frames[0][0].manual
    assert Tracks([source],manual.settings()).detail(0)==manual.detail(0)
    source.error='重复波长'
    assert not detect(source,DEFAULTS)
    assert Tracks([source]).sequence()[0][4]=='重复波长'


def test_mapping_never_implied_and_failure_is_local():
    seq=[spectrum([1220,1260,1300,1340,1380,1420]),
         spectrum([1221,1261,1341,1381,1421])]
    assert not len(Tracks(seq).sequence()[0][3])
    with pytest.raises(ValueError):
        Tracks(seq,dict(mapping=[1,2,2,3]))
    with pytest.raises(ValueError):
        Tracks(seq,dict(mapping=[4,3,2,1]))
    t=Tracks(seq,dict(mapping=[1,2,3,4]))
    frames=t.sequence()
    assert len(frames[0][3])==4 and solve(frames[0][3],frames[0][3]).rms==0
    assert frames[1][4]=='映射缺谷' and not len(frames[1][3])
    assert set(t.frames[1])=={0,1,3,4,5}


def test_independent_partial_fit():
    seq=[spectrum([1250+i,1300+2*i]+([1400] if i<2 else []),str(i)) for i in range(5)]
    known={str(i):(40+i,25) for i in range(5)}
    fits=fit_tracks(Tracks(seq),known,0)
    assert [f.dip for f in fits]==[1,0]
    assert fits[0].slope==pytest.approx(2000,abs=.01)
