from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import pytest
from frames import parse_frames,save_frame,next_number
from library import scan
from instrument import Instrument,Scan


def test_selection():
    assert parse_frames('1:2:7， 5-8,10,2',10)==[0,1,2,4,5,6,7,9]
    assert parse_frames('3',3)==[2]


@pytest.mark.parametrize('value',['','0','2,','3-2','1:0:3','4','-1','2.5'])
def test_limits(value):
    with pytest.raises(ValueError):
        parse_frames(value,3)


def test_capture(tmp_path):
    _,frame=Instrument(Scan()).run(True)
    assert save_frame(tmp_path,frame,False).name=='1.csv'
    assert not scan(tmp_path)[0]
    (tmp_path/'008.CSV').write_bytes(b'keep')
    assert next_number(tmp_path)==9
    with ThreadPoolExecutor(3) as pool:
        names=list(pool.map(lambda _:save_frame(tmp_path,frame,True).name,range(3)))
    assert set(names)=={'9.csv','10.csv','11.csv'}
    assert (tmp_path/'008.CSV').read_bytes()==b'keep'
    data,rejected=scan(tmp_path)
    assert len(data['.'])==3 and rejected
    for source in data['.']:
        np.testing.assert_allclose(source.x,frame[:,0]*1e9)
        np.testing.assert_array_equal(source.traces,frame[:,[3,1,2]].T)


def test_failure(tmp_path):
    def interrupted():
        yield [1,2,3,4]
        raise OSError('disk full')
    with pytest.raises(OSError):
        save_frame(tmp_path,interrupted(),True)
    assert not list(tmp_path.iterdir())


def test_local_round_trip(tmp_path):
    root=Path(__file__).resolve().parent.parent/'数据'
    if not root.is_dir():
        pytest.skip('需要本地光谱')
    batches,_=scan(root)
    total=0
    for j,batch in enumerate(batches.values()):
        folder=tmp_path/str(j)
        folder.mkdir()
        for i,r in enumerate(batch,1):
            c,a,b=r.traces
            path=save_frame(folder,np.column_stack((r.x*1e-9,a,b,c)),True)
            assert path.name==f'{i}.csv'
            total+=1
        data,rejected=scan(folder)
        assert not rejected and len(data['.'])==len(batch)
        for r,copy in zip(batch,data['.']):
            np.testing.assert_allclose(r.x,copy.x,atol=1e-9,rtol=0)
            np.testing.assert_array_equal(r.traces,copy.traces)
            assert r.error==copy.error
    assert total==259
