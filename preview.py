import os
import csv
os.environ['QT_QPA_PLATFORM']='windows'
from main import *
from tempfile import TemporaryDirectory
exceptions=[]
def capture_error(*exc):
    exceptions.append(exc)
    sys.__excepthook__(*exc)
sys.excepthook=capture_error
app=QApplication([])
app.setFont(QFont('Microsoft YaHei UI',10))
tmp_home=TemporaryDirectory()
os.environ['FIBER_HOME']=tmp_home.name
win=Window()
win.resize(1440,880)
win.setAttribute(Qt.WA_DontShowOnScreen);win.show()
def grab(name):
    app.processEvents()
    pix=win.grab()
    pix.scaledToWidth(1440,Qt.SmoothTransformation).save(name+'.png')
grab('monitor')
for i in range(9):
    win.nav.setCurrentRow(i)
    app.processEvents()
win.nav.setCurrentRow(1)
assert len(win.data)==31
count=0
for j in range(len(win.data)):
    win.group.setCurrentIndex(j)
    for i in range(len(win.seq)):
        win.files.setCurrentRow(i)
        assert win.seek.value()==i
        assert win.info.text().startswith(win.seq[i][0])
        count+=1
    for k in [1,2,0]:
        win.channel.setCurrentIndex(k)
assert count==259
win.group.setCurrentIndex(next(i for i,g in enumerate(win.data) if g.endswith('厚sio2/湿度-上升')))
win.files.setCurrentRow(3)
grab('replay')
win.nav.setCurrentRow(2)
win.inspector.pin()
win.files.setCurrentRow(2)
win.inspector.focus.setCurrentIndex(2)
win.inspector.zoom.setCurrentIndex(1)
grab('analysis')
assert len(win.inspector.lines)==3
out=Path(os.getenv('FIBER_SAMPLE',tmp_home.name))
win.inspector.save(out/'fit.png')
win.inspector.save(out/'fit.pdf')
assert (out/'fit.pdf').read_bytes().startswith(b'%PDF')
from PySide6.QtGui import QImage
assert QImage(str(out/'fit.png')).width()==1890
win.nav.setCurrentRow(1)
win.files.setCurrentRow(3)
win.set_reference()
assert win.ref==3
win.algorithm.setCurrentIndex(2)
win.files.setCurrentRow(2)
assert '跨度' in win.estimate(2)[1]
win.set_reference()
win.files.setCurrentRow(1)
assert win.estimate(1)[0] is not None
grab('inversion')
from reporting import generate
from pypdf import PdfReader
generate(win,out/'replay.pdf')
pages=PdfReader(out/'replay.pdf').pages
assert len(pages)==3 and '当前帧' in pages[0].extract_text()
win.nav.setCurrentRow(0)
grab('home')
win.nav.setCurrentRow(8)
grab('comparison')
assert len(win.compare.rows)==7 and win.compare.rows[-1][-1]=='试算'
win.nav.setCurrentRow(5)
def request(fault,scan=True):
    import time
    dev=win.devices
    dev.fault.setCurrentText(fault)
    dev.begin(scan)
    deadline=time.monotonic()+5
    while dev.job is not None and time.monotonic()<deadline:
        app.processEvents()
        time.sleep(.01)
    assert dev.job is None
    return dev.frame
assert request('超时') is None
assert request('断连') is None
assert request('正常',False) is None
assert request('正常').shape==(2001,4)
grab('devices')
win.nav.setCurrentRow(1)
win.algorithm.setCurrentIndex(1)
win.dt.setValue(2.5)
assert win.estimate(1)[0].temp==2.5
assert win.estimate(2)[0].temp==0
assert win.estimate(0)[0] is None
win.algorithm.setCurrentIndex(3)
assert '参考帧温度缺失' in win.estimate(1)[1]
editor=TemperatureEditor(win)
editor.populate({'2.csv':24.7,'3.csv':22.1})
editor.apply()
win.render()
assert abs(win.estimate(1)[0].temp-2.6)<1e-8
assert '本帧温度缺失' in win.estimate(3)[1]
win.files.setCurrentRow(1)
win.set_reference()
assert abs(win.estimate(2)[0].temp+2.6)<1e-8
win.files.setCurrentRow(2)
win.set_reference()
win.files.setCurrentRow(1)
baseline=win.estimate(1)[0].rh
win.nav.setCurrentRow(3)
cal=win.calibration
cal.name.setText('回归测试 · 临时配置')
cal.grid.item(0,1).setText('-800')
cal.save()
assert win.cal_id>0 and win.estimate(1)[0].rh!=baseline
grab('calibration')
win.nav.setCurrentRow(1)
grab('temperature')
win.archive()
win.nav.setCurrentRow(4)
assert win.history.snapshot[2][20]==24.7
win.history.filter.setCurrentIndex(1)
assert win.history.frames.rowCount()==2
win.history.filter.setCurrentIndex(0)
grab('history')
win.history.query.setText('不存在的记录')
assert not win.history.snapshot
win.history.query.clear()
assert len(win.history.snapshot)==12
from PySide6.QtCore import QUrl
win.jump(QUrl("batch:0"))
assert win.ref is None and win.group.currentIndex()==0
with TemporaryDirectory() as tmp:
    for sim in [False,True]:
        win.mode(sim)
        win.save(tmp+str('/%s.csv'%sim))
        with open(tmp+'/%s.csv'%sim,encoding='utf-8-sig') as f:
            assert len(list(csv.reader(f)))==1+len(win.seq)
win.theme()
win.toggle()
for i in range(37): win.step(1)
grab('simulation')
for i in range(23): win.step(1)
assert not win.timer.isActive()
win.nav.setCurrentRow(1)
assert not win.sim
win.nav.setCurrentRow(6)
win.settings.limits[0].setValue(1.25)
dialog=Simulation(win)
dialog.fields['period'].setValue(250)
assert dialog.config()['period']==250
dialog.close()
win.settings.dpi.setCurrentText('600')
win.settings.apply()
grab('settings')
win.sim_config={**win.sim_config,'wave':'阶跃','fault':'D3 失谷','period':500,'noise':.05}
win.model=simulate(win.sim_config)
win.mode(True)
win.files.setCurrentRow(30)
assert win.timer.interval()==500
assert '失谷' in win.badge.toolTip()
win.files.setCurrentRow(46)
grab('scenario')
generate(win,out/'simulation.pdf')
assert len(PdfReader(out/'simulation.pdf').pages)==5
win.inspector.save(out/'trend.png',True)
assert QImage(str(out/'trend.png')).width()==3780
snap=win.snapshot()
win.mode(False)
win.restore(snap)
assert win.sim_config['period']==500 and win.seq[30][4]=='D3 失谷'
win.nav.setCurrentRow(7)
win.alarms.search.setText('失谷')
assert win.alarms.rows
win.alarms.grid.setCurrentCell(0,0)
win.alarms.ack()
assert win.alarms.rows[0][-1]
win.alarms.search.clear()
grab('alarms')
win.close()
again=Window()
assert again.dark and again.journal.prefs["rh"]==1.25
again.nav.setCurrentRow(4)
assert again.history.snapshot[2][20]==24.7
again.restore(again.history.snapshot)
assert again.ref==2 and again.algorithm.currentIndex()==3
assert again.cal_id==1 and abs(again.estimate(1)[0].temp-2.6)<1e-8
assert again.estimate(1)[0].rh==again.history.snapshot[2][15]
again.algorithm.setCurrentIndex(1)
again.dt.setValue(-1.75)
snap=again.snapshot()
again.mode(True)
again.restore(snap)
assert again.dt.value()==-1.75 and again.estimate(1)[0].temp==-1.75
snap[1][10]='bad'
try:
    again.restore(snap)
except ValueError:
    pass
else:
    raise AssertionError('hash mismatch accepted')
again.nav.setCurrentRow(3)
assert again.calibration.versions.count()==2
again.calibration.versions.setCurrentIndex(1)
again.calibration.activate()
assert again.k[0,0]==-800
again.close()
tmp_home.cleanup()
assert not exceptions
print('OK')
