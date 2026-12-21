"""V0.7.0 transport contract, solver diagnostics and isolated GUI/report tests."""
import csv
import os
from pathlib import Path
import numpy as np
import pytest
from instrument import Instrument,MockBus,Scan
from comparison import comparisons
from analysis_core import COEFF
from spectra import ROOT


@pytest.mark.parametrize('n',[1001,2001,2002])
def test_acquire(n):
    dev=Instrument(Scan(points=n))
    model,arr=dev.run(True)
    assert model.startswith('MOCK,86142B') and arr.shape==(n,4)
    assert dev.bus.closed and 'INIT:IMM;*OPC?' in dev.bus.commands
    np.testing.assert_allclose(arr[[0,-1],0]*1e9,[1220,1480])
    np.testing.assert_allclose(arr[:,1]-arr[:,2],arr[:,3])


@pytest.mark.parametrize('mode,exc',[('超时',TimeoutError),('断连',ConnectionError),('点数不符',ValueError)])
def test_fault_reconnect(mode,exc):
    dev=Instrument(Scan(),fault=mode)
    with pytest.raises(exc):
        dev.run(True)
    assert dev.bus.closed
    assert Instrument(Scan()).run()[0].startswith('MOCK')


def test_cancellation_and_wrong_model(monkeypatch):
    device=Instrument(Scan())
    device.cancel()
    with pytest.raises(InterruptedError):
        device.run(True)
    monkeypatch.setattr(MockBus,'query',lambda self,cmd:'other,unknown,1')
    device=Instrument(Scan())
    with pytest.raises(ValueError,match='型号'):
        device.run(True)
    assert not device.bus.commands and device.bus.closed


@pytest.mark.parametrize('params',[dict(start=1650,stop=1250),dict(points=10002),
                                  dict(address='GPIB0::31::INSTR'),dict(timeout=1)])
def test_reject_invalid_setup(params):
    with pytest.raises(ValueError):
        Scan(**params).validate()


def test_visa_adapter_offline(monkeypatch):
    import pyvisa
    class Manager:
        closed=False
        def open_resource(self,address,open_timeout):
            assert address==Scan().address
            return MockBus(Scan())
        def close(self):
            self.closed=True
    manager=Manager()
    monkeypatch.setattr(pyvisa,'ResourceManager',lambda:manager)
    device=Instrument(Scan(),real=True)
    assert device.run(True)[1].shape==(2001,4)
    assert device.bus.closed and manager.closed


def test_pair_recovery():
    rows=comparisons(COEFF[:4],[-11924,-8453,-8228,-7519])
    assert [r[0] for r in rows]==['12','13','14','23','24','34','1234']
    for row in rows:
        np.testing.assert_allclose(row[4:7],[10,10,0],atol=1e-7)
    assert comparisons(np.ones((4,2)))[0][-1]=='秩不足'
    assert comparisons(COEFF[:4],COEFF[:4]@[60,0])[-1][-1]=='超跨度'
    assert comparisons(COEFF[:4])[0][-1]=='仅模型'
    assert comparisons(COEFF[:4],[0,0,0,20])[0][6]==10


def test_reference_table():
    path=ROOT/'02_论文正文'/'第五章_计算V0.1'/'method.csv'
    if not path.exists():
        pytest.skip('第五章对照表仅保存在本机')
    with path.open(encoding='utf-8-sig') as f:
        ref={r['group']:r for r in csv.DictReader(f)}
    for row in comparisons(COEFF[:4]):
        expected=[float(ref[row[0]][k]) for k in ['cond','H','T']]
        np.testing.assert_allclose(row[1:4],expected,rtol=1e-9)


def test_lightweight_empty(tmp_path,monkeypatch):
    from main import Window,QApplication,QPushButton
    monkeypatch.setenv('FIBER_HOME',str(tmp_path))
    monkeypatch.setenv('FIBER_DATA',str(tmp_path/'missing'))
    app=QApplication.instance() or QApplication([])
    w=Window()
    try:
        assert not w.seq and w.stack.currentWidget()==w.empty
        assert [w.nav.item(i).text().strip() for i in range(w.nav.count())]==[
            '光谱分析','历史记录','设备管理','系统设置']
        for i in (1,2,3,0):
            w.nav.setCurrentRow(i)
        for b in w.findChildren(QPushButton):
            assert b.text() not in ('模拟采集','实验回放','算法对比','播放','实验报告','报警记录','答辩演示')
        assert [w.profile.itemText(i) for i in range(w.profile.count())]==['仅看原谱','通用分析']
        for old in ('MI 厚膜升湿','MI 厚膜降湿','MI 薄膜湿度','LPFG S3'):
            with pytest.raises(ValueError,match='旧模板'):
                w.restore([['方法','定位配置'],['仅定位',old]])
        with pytest.raises(ValueError,match='旧模拟'):
            w.restore([['方法'],['模拟']])
    finally:
        w.close()
        app.processEvents()
