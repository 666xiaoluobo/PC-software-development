"""Device and algorithm pages."""
from datetime import datetime
from pathlib import Path
from frames import save_frame,next_number
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QThread,Qt
from PySide6.QtWidgets import (QWidget,QLabel,QVBoxLayout,QLineEdit,QFileDialog,
                               QMessageBox,QPlainTextEdit,QHeaderView)
from editors import action,line,table,fill,warning
from monitoring import combo,spin
from instrument import Scan,Instrument
from records import export_rows
from comparison import evaluate,display,HEAD


def heading(text):
    label=QLabel(text)
    label.setObjectName('heading')
    return label


class Request(QThread):
    def __init__(self,device,scan,parent):
        super().__init__(parent)
        self.device=device
        self.scan=scan
        self.error=''
        self.result=None

    def run(self):
        try:
            self.result=self.device.run(self.scan)
        except Exception as exc:
            self.error=type(exc).__name__+' · '+str(exc)


class Devices(QWidget):
    def __init__(self,w):
        super().__init__()
        self.setObjectName('card')
        self.w=w
        self.job=None
        self.frame=None
        box=QVBoxLayout(self)
        box.setContentsMargins(22,18,22,18)
        box.setSpacing(7)
        self.status=heading('等待操作')
        line(box,heading('光谱仪通信    /    Agilent 86142B'),None,self.status)
        self.source=combo(['模拟总线','GPIB · 未实机验证'],'模拟总线')
        self.fault=combo(['正常','超时','断连','点数不符'],'正常')
        cfg=w.journal.prefs.get('device',{})
        self.address=QLineEdit(cfg.get('address','GPIB0::23::INSTR'))
        self.timeout=spin(cfg.get('timeout',10000),100,60000,' ms',True)
        line(box,'接口',self.source,'故障注入',self.fault,'资源地址',self.address,'超时',self.timeout)
        self.start=spin(cfg.get('start',1220),350,1999.8,' nm')
        self.stop=spin(cfg.get('stop',1480),350.2,2000,' nm')
        self.points=spin(cfg.get('points',2001),3,10001,'',True)
        line(box,'起始',self.start,'终止',self.stop,'采样点数',self.points,None)
        self.probe=action('识别 / 重连',lambda:self.begin(False))
        self.pending=False
        self.folders=[str(w.journal.prefs.get('mock_folder',w.store.path.parent/'模拟扫描')),
                      w.journal.prefs.get('scan_folder','')]
        self.folder=QLineEdit()
        self.folder.setReadOnly(True)
        self.folder.setPlaceholderText('首次采集请选择实验文件夹')
        self.pick=action('保存目录',self.choose_folder)
        self.nextfile=QLabel()
        line(box,self.pick,self.folder,self.nextfile)
        self.sweep=action('手动采集一帧',lambda:self.begin(True),True)
        self.cancel=action('取消',self.abort)
        self.save=action('另存为',self.export)
        self.save.setEnabled(False)
        self.cancel.setEnabled(False)
        line(box,self.probe,self.sweep,self.cancel,None,self.save)
        self.plot=pg.PlotWidget(background=None)
        self.plot.showGrid(x=True,y=True,alpha=.18)
        self.plot.setLabel('bottom','波长 (nm)')
        self.plot.setLabel('left','C (dB)')
        self.plot.setMinimumHeight(92)
        box.addWidget(self.plot,2)
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(200)
        box.addWidget(self.log,1)
        self.log.appendPlainText('默认模拟总线。每次请求独立建连并释放。真实扫描前须确认 A / B / C 轨迹和单位。')
        self.controls=[self.source,self.fault,self.address,self.timeout,self.start,self.stop,self.points,self.probe,self.sweep]
        self.source.currentIndexChanged.connect(self.reset)
        self.reset()

    def choose_folder(self):
        name=QFileDialog.getExistingDirectory(self,'选择本次实验的保存目录',self.folder.text())
        if name:
            idx=self.source.currentIndex()
            if not idx:
                if Path(name).name!='模拟扫描':
                    name=str(Path(name)/'模拟扫描')
            if Path(name)==Path(self.folders[1-idx]):
                warning(self,ValueError('请分开存放模拟和实机数据'))
                return False
            self.folders[idx]=name
            self.w.journal.save(**{('scan_folder' if idx else 'mock_folder'):name})
            self.update_path()
        return bool(name)

    def update_path(self):
        name=self.folders[self.source.currentIndex()]
        self.folder.setText(name)
        self.folder.setToolTip(name)
        try:
            n=next_number(name) if name and Path(name).is_dir() else 1
            self.nextfile.setText(f'下一帧 {n}.csv')
        except OSError:
            self.nextfile.setText('目录不可读')

    def store_frame(self):
        try:
            if not self.source.currentIndex():
                Path(self.folder.text()).mkdir(exist_ok=True)
            path=save_frame(self.folder.text(),self.frame,bool(self.source.currentIndex()))
        except (OSError,ValueError) as exc:
            self.pending=True
            self.status.setText('未保存 · 可更换目录后重试')
            self.log.appendPlainText(str(exc))
            self.save.setText('重试保存')
            self.source.setEnabled(False)
            self.probe.setEnabled(False)
            self.sweep.setEnabled(False)
            return
        self.pending=False
        self.busy(False)
        self.save.setText('另存为')
        self.status.setText('已保存 '+path.name)
        self.log.appendPlainText(str(path))
        self.update_path()

    def reset(self,*_):
        self.update_path()
        self.fault.setEnabled(self.source.currentIndex()==0)
        self.frame=None
        self.save.setEnabled(False)
        self.plot.clear()
        self.status.setText('等待操作')

    def busy(self,active):
        for v in self.controls:
            v.setEnabled(not active)
        self.fault.setEnabled(not active and not self.source.currentIndex())
        self.cancel.setEnabled(active)
        self.pick.setEnabled(not active)

    def begin(self,scan):
        if self.job is not None or self.pending:
            return
        cfg=Scan(self.address.text().strip().upper(),self.start.value(),self.stop.value(),
                 self.points.value(),self.timeout.value())
        try:
            cfg.validate()
        except ValueError as exc:
            return warning(self,exc)
        real=bool(self.source.currentIndex())
        if scan:
            if not self.folder.text() and not self.choose_folder():
                return
            try:
                folder=Path(self.folder.text())
                if not real:
                    folder.mkdir(exist_ok=True)
                if not folder.is_dir():
                    raise ValueError('请选择有效的实验目录')
            except (ValueError,OSError) as exc:
                return warning(self,exc)
        if real and scan and QMessageBox.question(self,'确认真实仪器配置',
                '将关闭连续扫描并写入扫描范围、点数和 ASCII 格式，完成后不恢复仪器设置。已确认 A、B 为 dBm，C 为归一化 dB 且网格一致？',
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        self.w.journal.save(device=vars(cfg))
        self.reset()
        self.busy(True)
        self.status.setText('扫描中' if scan else '识别中')
        self.job=Request(Instrument(cfg,real,self.fault.currentText()),scan,self)
        self.job.finished.connect(self.finish)
        self.job.start()

    def abort(self):
        if self.job:
            self.job.device.cancel()
            self.status.setText('等待当前 I/O 返回')

    def finish(self):
        job=self.job
        self.job=None
        self.busy(False)
        prefix=datetime.now().strftime('%H:%M:%S')+'  '+self.source.currentText()+'  '
        if job.device.cancelled.is_set():
            job.error='已取消'
        if job.error:
            self.status.setText('请求结束 · 未采集')
            self.log.appendPlainText(prefix+job.error)
            self.w.journal.record(self.source.currentText(),'设备请求',[job.error[:200]])
        else:
            identity,self.frame=job.result
            self.status.setText('完成 · 已释放连接')
            self.log.appendPlainText(prefix+identity)
            if self.frame is not None:
                self.plot.plot(self.frame[:,0]*1e9,self.frame[:,3],pen=pg.mkPen(self.w.accent,width=1.6))
                self.plot.autoRange()
                self.save.setEnabled(True)
                self.store_frame()
                self.log.appendPlainText(f'A / B / C   {len(self.frame)} 点   ·   三路长度一致')
        job.deleteLater()

    def export(self):
        if self.pending:
            return self.store_frame()
        if self.frame is None:
            return
        real=bool(self.source.currentIndex())
        path,_=QFileDialog.getSaveFileName(self,'导出轨迹','scan.csv' if real else 'mock.csv','CSV (*.csv)')
        if path:
            try:
                first='Wavelength' if real else 'MOCK_Wavelength'
                export_rows(path,[[first,'Power1','Power2','Power3'],*self.frame])
            except OSError as e:
                warning(self,e)


class Compare(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w
        self.setObjectName('card')
        box=QVBoxLayout(self)
        box.setContentsMargins(20,20,20,20)
        self.sigma=spin(10,0,1000,' pm')
        self.sigma.valueChanged.connect(self.refresh)
        line(box,heading('六组双谷与四谷反演'),None,'位移标准差',self.sigma,action('导出对比表',self.export),action('返回监测',lambda:w.nav.setCurrentRow(0)))
        self.info=QLabel()
        self.info.setWordWrap(True)
        box.addWidget(self.info)
        line(box,action('上一帧',lambda:self.move(-1)),action('下一帧',lambda:self.move(1)),None)
        self.grid=table(HEAD)
        self.grid.horizontalHeader().setSectionResizeMode(6,QHeaderView.ResizeToContents)
        box.addWidget(self.grid,3)
        self.chart=pg.PlotWidget(background=None)
        self.chart.hideButtons()
        self.chart.setLabel('left','传播标准差')
        self.chart.showGrid(y=True,alpha=.2)
        box.addWidget(self.chart,2)
        text=QLabel('蓝色为湿度（%RH），橙色为温度（°C）。各谷位移误差假定独立同方差。尺度化 κ 使用 25 %RH 和 20 °C。四谷 RMS 按所有四个通道回代，双谷自身无残差自由度。超跨度行仅供诊断。')
        text.setWordWrap(True)
        box.addWidget(text)

    def move(self,direction):
        self.w.manual(direction)
        self.refresh()

    def refresh(self,*_):
        w=self.w
        rows,reason=evaluate(w,self.sigma.value())
        self.rows=rows
        name=w.seq[w.files.currentRow()][0]
        label=w.cal_label() if w.profile.currentText()!='LPFG S3' else 'MI 名义系数'
        if w.sim and rows[-1][4] is not None:
            f=w.seq[w.files.currentRow()]
            reason+=f'    四谷解减设定值：{rows[-1][4]-f[5]:+.4f} %RH，{rows[-1][5]-f[6]:+.4f} °C'
        self.info.setText(f'{w.scope()}   /   {name}    ·    {label}    ·    {reason}')
        fill(self.grid,[display(row) for row in rows])
        self.chart.clear()
        self.chart.getAxis('bottom').setTicks([[(i,r[0]) for i,r in enumerate(rows)]])
        for j,color in enumerate([w.accent,'#d9822b']):
            heights=[r[2+j] or 0 for r in rows]
            self.chart.addItem(pg.BarGraphItem(x=np.arange(7)+(.17 if j else -.17),width=.3,height=heights,brush=color,pen=None))
        self.chart.autoRange()

    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'保存对比表','comparison.csv','CSV (*.csv)')
        if path:
            try:
                export_rows(path,[['条件','位移标准差_pm',*HEAD]]+[[self.info.text(),self.sigma.value(),*r] for r in self.rows])
            except OSError as exc:
                warning(self,exc)
