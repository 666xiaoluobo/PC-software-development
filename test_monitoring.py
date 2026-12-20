"""V0.6 regression tests without private laboratory data."""
import numpy as np
from figures import ticks
from monitoring import Journal
from records import Store
from spectra import simulate
from analysis_core import locate


def test_tick_units():
    for bounds,expected in [((1318,1358),'1330'),((0,30),'30'),((-2,2),'0'),((.1,.7),'0.2')]:
        labels=dict(ticks(*bounds))
        assert expected in labels.values()
        for value,label in labels.items():
            assert np.isclose(float(label),value)
            assert label!='-0'


def test_repeatable_scenario():
    cfg=dict(frames=21,humidity=10,temperature=-5,wave='阶跃',noise=.1,seed=123,fault='D3 失谷')
    frames=simulate(cfg)
    assert frames[0][5:]==(0,0)
    assert frames[-1][5:]==(10,-5)
    assert frames[10][4]=='D3 失谷' and len(frames[10][3])==0
    assert frames[12][4]=='模型设定'
    np.testing.assert_array_equal(frames[0][2],simulate(cfg)[0][2])
    assert not np.array_equal(frames[0][2],simulate(dict(cfg,seed=100))[0][2])
    assert simulate(dict(cfg,wave='斜坡',fault='噪声突增'))[10][5:]==(5,-2.5)


def test_fit_window():
    x=np.linspace(1200,1220,201)
    y=(x-1210.08)**2
    windows=[]
    z,state=locate(x,y,[1210],4,5,windows)
    assert windows==[(1210,4,101)]
    assert state=='ok' and np.isclose(z[0],1210.08,rtol=0,atol=1e-8)


def test_preferences_preserve_legacy(tmp_path):
    store=Store(tmp_path)
    j=Journal(store)
    j.save(rh=2,dark=True)
    j.save(gate_rms=5)
    store.db.close()
    store=Store(tmp_path)
    j=Journal(store)
    assert j.prefs['dark'] and j.prefs['rh']==2 and j.prefs['gate_rms']==5
    assert not store.db.execute("SELECT 1 FROM sqlite_master WHERE name='alarms'").fetchone()
    store.db.close()
