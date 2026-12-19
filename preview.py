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
assert win.trends.metric.currentIndex()==0 and not win.trends.lines
grab('monitor')
win.trends.metric.setCurrentIndex(1)
for i in range(10):
    win.nav.setCurrentRow(i)
    app.processEvents()
win.nav.setCurrentRow(1)
assert len(win.data)==31
count=0
counts=[]
for j in range(len(win.data)):
    win.group.setCurrentIndex(j)
    assert win.profile.currentText()==AUTO
    assert win.tracks and not win.tracks.mapping
    for i in range(len(win.seq)):
        frame=win.tracks.frames[i]
        counts.append(len(frame))
        assert all(np.isfinite(d.nm) and np.isfinite(d.db) for d in frame.values())
        assert not len(win.seq[i][3])
        win.files.setCurrentRow(i)
        assert win.seek.value()==i
        assert win.info.text().startswith(win.seq[i][0])
        count+=1
    for k in [1,2,0]:
        win.channel.setCurrentIndex(k)
assert count==259 and sum(map(bool,counts))==235 and sum(counts)==1066
out=Path(os.getenv('FIBER_SAMPLE',tmp_home.name))
win.group.setCurrentIndex(next(j for j,g in enumerate(win.data) if g.endswith('厚sio2/稳定性')))
assert win.tracks.count==7 and all(list(f)==list(range(7)) for f in win.tracks.frames)
win.files.setCurrentRow(9)
assert len(win.trends.lines)==7
grab('tracking')
win.inspector.save(out/'七谷趋势.pdf',True)
win.resize(920,480)
app.processEvents()
assert win.minimumSizeHint().height()<=480
win.resize(1440,880)
app.processEvents()
win.nav.setCurrentRow(2)
def configure_filter():
    dlg=app.activeModalWidget()
    panel=dlg.findChild(track_ui.FilterPanel)
    panel.method.setCurrentIndex(2)
    panel.enabled.setChecked(True)
    panel.region.setRegion((1250,1500))
    app.processEvents()
    dlg.grab().save(str(out/'filter.png'))
    next(b for b in dlg.findChildren(QPushButton) if b.text()=='应用并重新跟踪').click()
QTimer.singleShot(80,configure_filter)
win.inspector.processing.click()
assert win.tracks.process['band']==[1250,1500] and len(win.inspector.lines)==2
grab('filtered')
win.inspector.save(out/'滤波对照.pdf')
win.inspector.view.setCurrentIndex(3)
assert len(win.inspector.lines)==10
grab('overlay')
win.inspector.save(out/'整批叠加.pdf')
snap_filter=win.snapshot()
from PySide6.QtWidgets import QLineEdit
def select_some():
    dlg=app.activeModalWidget()
    line=dlg.findChild(QLineEdit)
    line.setText('1:2:5,8,10')
    line.textEdited.emit(line.text())
    app.processEvents()
    dlg.grab().save(str(out/'choose.png'))
    next(b for b in dlg.findChildren(QPushButton) if b.text()=='应用').click()
QTimer.singleShot(80,select_some)
win.inspector.choose.click()
assert win.indices==[0,2,4,7,9] and len(win.seq)==5
assert [line[0] for line in win.inspector.lines]==['#1','#3','#5','#8','#10']
grab('selected')
subset=win.snapshot()
assert [r[10] for r in subset[1:]]==[win.data[win.group.currentData()][i].digest for i in win.indices]
win.restore(subset)
assert win.indices==[0,2,4,7,9]
win.files.setCurrentRow(4)
assert list(win.trends.lines[0][1])==[1,3,5,8,10]
win.select_frames([4],4)
assert len(win.seq)==1
win.select_frames(list(range(10)),4)
assert not win.subset

win.track_settings.clear()
win.reprocess()
win.restore(snap_filter)
assert win.tracks.process==dict(method=2,bins=60,band=[1250,1500])
win.track_settings.clear()
win.reprocess()
win.files.setCurrentRow(9)
win.nav.setCurrentRow(1)
win.trends.checks[5].setChecked(False)
assert len(win.trends.lines)==6
win.trends.all_dips()
win.nav.setCurrentRow(2)
win.inspector.focus.setCurrentIndex(7)
assert win.inspector.marks[0][0]=='P7'
win.inspector.save(out/'P7.pdf')
win.nav.setCurrentRow(1)
track_ui.export_tracks(win.tracks,out/'全谱轨迹.csv')
from reporting import generate
generate(win,out/'全谱报告.pdf')
def select_map():
    dlg=app.activeModalWidget()
    tabs=dlg.findChild(QTabWidget)
    tabs.setCurrentIndex(1)
    app.processEvents()
    dlg.grab().save(str(out/'parameters.png'))
    tabs.setCurrentIndex(2)
    fields=tabs.currentWidget().findChildren(QComboBox)
    for n,field in enumerate(fields):
        field.setCurrentIndex(n+2)
    next(b for b in dlg.findChildren(QPushButton) if b.text()=='应用并重新跟踪').click()
QTimer.singleShot(40,select_map)
track_ui.edit(win)
assert win.tracks.mapping==[1,2,3,4]
win.files.setCurrentRow(6)
win.set_reference()
win.algorithm.setCurrentIndex(2)
assert win.estimate(7)[0] and not win.estimate(0)[0]
snapshot=win.snapshot()
win.profile.setCurrentIndex(0)
win.restore(snapshot)
assert win.tracks.mapping==[1,2,3,4] and win.ref==6
assert win.snapshot()[8][-2]==snapshot[8][-2]
win.track_settings.clear()
win.group.setCurrentIndex(next(i for i,g in enumerate(win.data) if g.endswith('厚sio2/湿度-上升')))
win.profile.setCurrentText('MI 厚膜升湿')
win.files.setCurrentRow(3)
assert win.trends.metric.currentIndex()==1 and len(win.trends.lines)==4
win.trends.checks[0].setChecked(False)
assert len(win.trends.lines)==3 and win.trends.lines[0][0]=='D2'
win.trends.all_dips()
win.trends.metric.setCurrentIndex(7)
assert not win.trends.lines
win.trends.metric.setCurrentIndex(4)
assert win.trends.lines[0][2][0]==min(win.seq[0][2][0])
win.trends.metric.setCurrentIndex(1)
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
assert win.trends.metric.currentIndex()==1
win.trends.metric.setCurrentIndex(5)
grab('inversion')
from reporting import generate
from pypdf import PdfReader
generate(win,out/'replay.pdf')
pages=PdfReader(out/'replay.pdf').pages
assert len(pages)==3 and '当前帧' in pages[0].extract_text()
win.nav.setCurrentRow(0)
grab('home')
win.nav.setCurrentRow(9)
assert len(win.catalog.keys)==259
win.register.export(out/'catalog.csv')
win.catalog.search.setText('厚sio2/湿度-上升')
assert len(win.catalog.keys)==11
grab('catalog')
from unittest.mock import patch
with patch.object(QFileDialog,'getOpenFileName',return_value=('','')), \
     patch.object(QFileDialog,'getSaveFileName',return_value=(str(out/'review-ui.zip'),'')), \
     patch.object(QMessageBox,'information') as done:
    win.catalog.review()
    assert '259 份' in done.call_args.args[2]
for size in [(920,480),(1280,670),(1440,880)]:
    win.resize(*size)
    for page in range(10):
        win.nav.setCurrentRow(page)
        app.processEvents()
        view=win.stack.currentWidget()
        assert not isinstance(view,QScrollArea)
        assert win.size().toTuple()==size
        assert win.nav.verticalScrollBar().maximum()==0
        assert view.width()>=view.minimumSizeHint().width(), (size,page,view.minimumSizeHint())
        assert view.height()>=view.minimumSizeHint().height(), (size,page,view.minimumSizeHint())
        if page<3:
            for control in (win.play,win.chart,win.cal_button,*win.metrics,win.seek):
                assert control.isVisible() and win.rect().contains(control.mapTo(win,control.rect().bottomRight()))
        if size==(920,480) and page==1:
            grab('compact')
win.catalog.search.setText('厚sio2/湿度-上升')
win.resize(1440,880)
app.processEvents()
win.catalog.grid.setCurrentCell(1,0)
win.catalog.open()
assert win.files.currentRow()==1
win.nav.setCurrentRow(0)
key=win.temp_key()[1]
record_key=(win.group.currentData(),*key)
win.register.update([record_key+('测试样品','','','不适用','临时验收')])
assert '不适用' in win.estimate(1)[1]
win.register.update([record_key+('MI · 厚sio2','湿度-上升','','待核实','目录线索，未核实具体工况')])
win.journal.save(gate_rms=500.)
win.render()
assert '残差拦截' in win.estimate(1)[1]
assert win.snapshot()[2][15]=='' and win.snapshot()[2][17]>1700
assert win.snapshot()[2][29].startswith('D')
from comparison import evaluate
assert evaluate(win,10)[0][-1][-1]=='残差拦截'
win.resize(1280,720)
grab('quality')
assert win.size().width()==1280 and win.size().height()==720
from evidence import current
current(win,out/'batch.zip')
generate(win,out/'blocked.pdf')
assert '残差拦截 1 帧' in PdfReader(out/'blocked.pdf').pages[0].extract_text()
win.journal.save(gate_rms=0.)
win.resize(1920,1080)
app.processEvents()
assert win.width()==1920
grab('wide')
win.resize(1440,880)
win.render()
win.save(out/'replay.csv')
demo=Demo(win)
demo.setAttribute(Qt.WA_DontShowOnScreen)
demo.resize(1280,720)
demo.show()
demo.timer.stop()
demo.advance()
demo.jump(1)
demo.jump(1)
demo.frame=15
demo.draw()
app.processEvents()
assert demo.cards[-1][1].text()=='D3 失谷'
demo.grab().scaledToWidth(1280,Qt.SmoothTransformation).save('demo.png')
demo.reject()
assert win.ref==2 and win.files.currentRow()==1 and not win.sim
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
dev=win.devices
folder=Path(dev.folder.text())
assert [p.name for p in folder.glob('*.csv')]==['1.csv']
assert request('正常').shape==(2001,4)
assert (folder/'2.csv').is_file() and dev.nextfile.text()=='下一帧 3.csv'
grab('devices')
from unittest.mock import patch
with patch('workbench.save_frame',side_effect=PermissionError('模拟写入失败')):
    assert request('正常').shape==(2001,4)
    assert dev.pending and not dev.sweep.isEnabled() and not dev.source.isEnabled()
dev.save.click()
assert not dev.pending and (folder/'3.csv').is_file() and dev.sweep.isEnabled()
assert request('点数不符') is None and not (folder/'4.csv').exists()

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
win.trends.metric.setCurrentIndex(7)
assert len(win.trends.lines)==4 and '-837.70' in win.trends.title
grab('dipfit')
win.inspector.save(out/'dipfit.pdf',True)
win.trends.yaxis.actions()[1].trigger()
assert '-0.83770' in win.trends.title
grab('wavelength')
win.inspector.save(out/'波长拟合.pdf',True)
win.trends.yaxis.actions()[2].trigger()
assert len(win.trends.fit_rows)==5 and win.trends.fit_rows[1][-1]=='dB'
grab('intensity')
win.trends.errors.setChecked(True)
grab('residuals')
win.inspector.save(out/'残差.pdf',True)
win.trends.errors.setChecked(False)
win.trends.yaxis.actions()[0].trigger()
win.trends.metric.setCurrentIndex(8)
assert '-354.70' in win.trends.title
win.trends.metric.setCurrentIndex(5)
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
