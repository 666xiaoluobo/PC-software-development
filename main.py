from dataclasses import replace
import variables
from tracking import Tracks,AUTO
import track_ui
from trends import Trends
import sys
from workbench import Devices
from symbols import icon
from PySide6.QtCore import QSize
import json
from monitoring import Journal, Settings
from inspection import Inspector
import sqlite3
import hashlib
from datetime import datetime
from editors import History
from records import Store, export_rows, dump
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
import pyqtgraph as pg
from spectra import ROOT, prepare, scan, np
from PySide6.QtCore import QThread
from PySide6.QtGui import QShortcut, QKeySequence
from pathlib import Path
from html import escape
import os
from analysis_core import VERSION

class Loader(QThread):
    def run(self):
        try:
            self.result = scan(self.root,self.mapping)
        except Exception as exc:
            self.result = {},[(self.root,str(exc))]


def button(label, action):
    b = QPushButton(label)
    b.clicked.connect(lambda: action())
    return b

def panel(parent, stretch=0, horizontal=False, name='card'):
    frame = QFrame()
    frame.setObjectName(name)
    parent.addWidget(frame,stretch)
    box = (QHBoxLayout if horizontal else QVBoxLayout)(frame)
    box.setContentsMargins(11,9,11,9)
    frame.setProperty("panel",True)
    box.setSpacing(9)
    return box

def title(box, text):
    w = QLabel(text)
    w.setObjectName('heading')
    box.addWidget(w)
    return w

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('光谱传感采集与分析系统  ·  轻量版 V'+VERSION)
        area = self.screen().availableGeometry()
        self.setMinimumSize(920,480)
        self.resize(min(1440,area.width()-18),min(880,area.height()-48))
        self.store=Store()
        self.variables={}
        self.data = {}
        self.rejected = []
        self.worker = None
        self.journal=Journal(self.store)
        self.seq=[]
        self.sources=[]
        self.indices=[]
        self.subset=False
        self.dark=self.journal.prefs['dark']
        root = QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        side = panel(root,name='rail')
        title(side,'光谱传感')
        side.addSpacing(10)
        self.nav = QListWidget()
        self.nav.setFixedWidth(130)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setIconSize(QSize(21,21))
        for key,label in [('monitor','光谱分析'),('clock','历史记录'),('plug','设备管理'),('settings','系统设置')]:
            self.nav.addItem(QListWidgetItem(icon(key),'  '+label))
        side.addWidget(self.nav)
        side.addWidget(QLabel('  LOCAL    /    V'+VERSION))
        body = panel(root,1,name='base')
        head = panel(body,horizontal=True)
        self.brand=title(head,'光谱传感采集与分析系统')
        head.addStretch()
        self.open_button = button('打开目录',self.open_root)
        head.addWidget(self.open_button)
        self.column_button=button('列映射',lambda:variables.map_columns(self))
        self.column_button.setToolTip('自定义 CSV 波长列、测量列及单位')
        head.addWidget(self.column_button)
        head.addWidget(button('切换主题',self.theme))
        head.addWidget(button('全屏 / F11',self.full))
        self.stack = QStackedWidget()
        body.addWidget(self.stack,1)
        main = QWidget()
        self.stack.addWidget(main)
        self.workspace=main
        self.empty=QWidget()
        welcome=QVBoxLayout(self.empty)
        welcome.setAlignment(Qt.AlignCenter)
        title(welcome,'打开本地光谱开始分析')
        welcome.addWidget(QLabel('选择包含光谱 CSV 的文件夹，或在设备管理中手动采集。'))
        line=QHBoxLayout()
        welcome.addLayout(line)
        choose=button('打开光谱目录',self.open_root)
        choose.setObjectName('active')
        line.addWidget(choose)
        line.addWidget(button('设备管理',lambda:self.nav.setCurrentRow(2)))
        mid = QHBoxLayout(main)
        mid.setContentsMargins(0,0,0,0)
        seq = panel(mid)
        self.drawer = seq.parentWidget()
        self.drawer.setFixedWidth(192)
        self.drawer.hide()
        title(seq,'光谱文件')
        self.files = QListWidget()
        seq.addWidget(self.files)
        self.plots=plots=QVBoxLayout()
        mid.addLayout(plots,1)
        bar = panel(plots,horizontal=True)
        bar.addWidget(button('☰ 文件',self.pick_file))
        self.group = QComboBox()
        self.group.setMinimumContentsLength(8)
        self.group.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.group.setMaximumWidth(340)
        self.group.view().setMinimumWidth(530)
        self.group.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.group.setMaxVisibleItems(14)
        bar.addWidget(self.group,2)
        self.info = QLabel()
        self.info.setMinimumWidth(120)
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        bar.addWidget(self.info,1)
        self.channel = QComboBox()
        self.channel.setToolTip('选择用于显示、特征提取与拟合的分析通道')
        self.polarity=QComboBox()
        self.polarity.addItems(['寻谷','寻峰'])
        self.units=QComboBox()
        self.units.addItems(['dB','dBm','mW','%','a.u.'])
        self.units.setToolTip('指定当前读数的实际单位，不做数值转换')
        bar.addWidget(self.channel)
        bar.addWidget(self.units)
        self.methods = panel(plots,horizontal=True)
        self.profile = QComboBox()
        self.profile.addItems(['仅看原谱',AUTO])
        self.tracks=None
        self.track_settings={}
        self.reference = button('设为参考',self.set_reference)
        for control in [self.profile,self.polarity,self.reference]:
            self.methods.addWidget(control)
        self.methods.addStretch()
        self.profile.currentIndexChanged.connect(self.change_analysis)
        self.ref = None
        box = panel(plots,5)
        self.inspector=Inspector(self)
        box.addWidget(self.inspector)
        heading=QHBoxLayout()
        box.addLayout(heading)
        self.caption=title(heading,'')
        heading.setStretch(0,1)
        self.expand=button('展开光谱',self.toggle_chart)
        heading.addWidget(self.expand)
        heading.addWidget(button('导出光谱',self.inspector.export))
        self.chart = pg.PlotWidget()
        box.addWidget(self.chart)
        self.chart.scene().sigMouseClicked.connect(lambda event: track_ui.pick(self,event))
        box = panel(plots,3)
        heading=QHBoxLayout()
        box.addLayout(heading)
        self.trends=Trends(self,heading)
        heading.addWidget(button('导出趋势',lambda:self.inspector.export(True)))
        self.trend = pg.PlotWidget()
        box.addWidget(self.trend)
        self.caption.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        for p in [self.chart,self.trend]:
            p.hideButtons()
            p.setMenuEnabled(False)
            p.showGrid(x=True,y=True,alpha=.18)
            p.setMinimumSize(320,100)
        ctrl = panel(plots,horizontal=True)
        ctrl.addWidget(button('上一帧',lambda:self.manual(-1)))
        ctrl.addWidget(button('下一帧',lambda:self.manual(1)))
        self.seek = QSlider(Qt.Horizontal)
        ctrl.addWidget(self.seek,1)
        self.counter = QLabel()
        ctrl.addWidget(self.counter)
        ctrl.addWidget(button('存档',self.archive))
        ctrl.addWidget(button('导出',self.export))
        right = QVBoxLayout()
        mid.addLayout(right)
        self.metrics = []
        self.metric_titles=[]
        for name in ['实验变量','特征数']:
            box = panel(right)
            box.parentWidget().setFixedWidth(235)
            self.metric_titles.append(title(box,name))
            self.metric_titles[-1].setTextFormat(Qt.PlainText)
            val = QLabel()
            val.setTextFormat(Qt.PlainText)
            self.metrics.append(val)
            box.addWidget(val)
        box = panel(right,1)
        self.diagnostics=box.parentWidget()
        state_row=QHBoxLayout()
        box.addLayout(state_row)
        self.state=title(state_row,'')
        self.track_button=button('特征设置',lambda:track_ui.edit(self))
        self.track_button.setToolTip('Ctrl 单击切换特征，Shift 单击补选。')
        state_row.addWidget(self.track_button)
        self.quality=QLabel()
        self.quality.setWordWrap(True)
        box.addWidget(self.quality)
        self.values = QLabel()
        self.values.setMinimumWidth(1)
        self.values.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        box.addWidget(self.values)
        box.addStretch()
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        self.note.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        box.addWidget(self.note)
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.anchorClicked.connect(self.jump)
        self.history=History(self)
        self.devices=Devices(self)
        self.settings=Settings(self)
        for page in [self.history,self.devices,self.settings,self.empty]:
            self.stack.addWidget(page)
        self.files.currentRowChanged.connect(self.render)
        self.seek.valueChanged.connect(self.files.setCurrentRow)
        self.channel.currentIndexChanged.connect(self.switch_channel)
        self.polarity.currentIndexChanged.connect(self.change_analysis)
        self.units.currentIndexChanged.connect(self.change_analysis)
        self.group.currentIndexChanged.connect(self.reload)
        self.nav.currentRowChanged.connect(self.page)
        self.nav.setCurrentRow(0)
        self.theme(False)
        self.keys = []
        for key,cmd in [('Ctrl+Right',lambda:self.manual(1)),('Ctrl+Left',lambda:self.manual(-1)),('Ctrl+O',self.open_root),('Ctrl+E',self.export)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(lambda fn=cmd: fn() if self.stack.currentIndex()==0 or fn==self.open_root else None)
            self.keys.append(shortcut)
        self.status=QLabel()
        self.status.setMinimumWidth(1)
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        body.addWidget(self.status)
        default = ROOT/'数据'
        if getattr(sys,'frozen',False):
            exe = Path(sys.executable).parent
            default = exe/'数据'
            if not default.exists() and exe.parent.name=='dist' and exe.parent.parent.name=='04_上位机软件':
                default = exe.parent.parent.parent/'数据'
        self.load_root(Path(os.environ.get("FIBER_DATA") or self.journal.prefs["root"] or default),True)
        self.fit_workspace()
        if '--smoke-test' in sys.argv:
            def smoke():
                name='loaded' if self.seq else 'empty'
                (self.store.path.parent/'smoke.txt').write_text(name,encoding='utf8')
                self.close()
            QTimer.singleShot(300,smoke)

    def pick_file(self):
        if self.width()>=1100:
            self.drawer.setVisible(self.drawer.isHidden())
            return
        names=[row[0] for row in self.seq]
        name,ok=QInputDialog.getItem(self,'光谱文件','选择文件',names,self.files.currentRow(),False)
        if ok:
            self.files.setCurrentRow(names.index(name))

    def toggle_chart(self):
        panel=self.trend.parentWidget()
        panel.setVisible(panel.isHidden())
        self.expand.setText('显示趋势' if panel.isHidden() else '展开光谱')

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_workspace()

    def fit_workspace(self):
        if not hasattr(self,'empty'):
            return
        compact=self.width()<1360 or self.height()<800
        self.brand.setText('光谱分析' if compact else '光谱传感采集与分析系统')
        small=self.height()<680 or self.width()<1200
        if getattr(self,'dense',None)!=small:
            self.dense=small
            for frame in self.findChildren(QFrame):
                if frame.property("panel"):
                    layout=frame.layout()
                    layout.setContentsMargins(*((6,3,6,3) if small else (11,9,11,9)))
                    layout.setSpacing(3 if small else 9)
            for label in self.metric_titles:
                layout=label.parentWidget().layout()
                layout.setDirection(QBoxLayout.LeftToRight if small else QBoxLayout.TopToBottom)
                label.parentWidget().setFixedWidth(224 if small else 235)
            self.diagnostics.setFixedWidth(224 if small else 235)
            for plot in (self.chart,self.trend):
                plot.setMinimumHeight(88 if small else 100)
            self.theme(False)
        self.nav.setIconSize(QSize(17,17) if small else QSize(21,21))
        self.nav.setFixedWidth(116 if compact else 130)
        self.files.setStyleSheet("QListWidget::item {padding:5px 3px;}" if small else "")
        self.nav.setStyleSheet('QListWidget::item {padding:3px 2px;}' if small else 'QListWidget::item {padding:6px 3px;}' if compact else '')
        if self.width()<1100:
            self.drawer.hide()
        self.drawer.setFixedWidth(98 if self.width()<1100 else 135 if compact else 192)

    def closeEvent(self,event):
        if self.devices.job is not None:
            self.devices.abort()
            self.status.setText('设备请求正在结束，请待完成后再关闭')
            event.ignore()
            return
        if self.devices.pending and QMessageBox.question(self,'有未保存的光谱',
                '保存失败。确定放弃此帧并退出？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            event.ignore()
            return
        if self.worker and self.worker.isRunning():
            self.worker.wait()
        self.store.db.close()
        event.accept()

    def open_root(self):
        if not self.open_button.isEnabled():
            return
        path=QFileDialog.getExistingDirectory(self,'选择本地光谱根目录')
        if path:
            self.load_root(Path(path))

    def load_root(self,root,sync=False,mapping=None):
        self.open_button.setEnabled(False)
        self.column_button.setEnabled(False)
        self.status.setText('正在读取光谱…')
        self.worker=Loader(self)
        self.worker.root=root
        self.worker.mapping=mapping
        if sync:
            self.worker.run()
            self.loaded()
        else:
            self.worker.finished.connect(self.loaded)
            self.worker.start()

    def loaded(self):
        self.open_button.setEnabled(True)
        self.column_button.setEnabled(True)
        data,rejected=self.worker.result
        if not data:
            self.status.setText(f'未找到有效光谱 · 跳过 {len(rejected)} 份 · 保留当前数据，请重新打开目录')
            return
        self.data,self.rejected=data,rejected
        self.group.blockSignals(True)
        self.group.clear()
        for name,items in data.items():
            self.group.addItem(f'{name.removeprefix("MI湿度/MI湿度/")}   ({len(items)})',name)
        self.group.setCurrentIndex(0)
        self.group.blockSignals(False)
        self.files.clear()
        self.seq=[]
        self.reload()
        self.nav.setCurrentRow(0)
        self.page(0)
        self.status.setText(f'本地索引   {len(data)} 批  /  {sum(map(len,data.values()))} 份    ·    跳过 {len(rejected)} 份    |    Ctrl + ← / → 切帧    Ctrl + E 导出')
        self.status.setToolTip(str(self.worker.root))

    def full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_F11 or (e.key()==Qt.Key_Escape and self.isFullScreen()):
            self.full()
        else:
            super().keyPressEvent(e)

    def theme(self,flip=True):
        if flip:
            self.dark = not self.dark
            self.journal.save(dark=self.dark)
            if self.nav.currentRow()==3:
                self.settings.theme.setCurrentIndex(int(self.dark))
        bg,card,ink,line,accent = ('#101923','#172536','#e4f0fc','#344659','#51e3ce') if self.dark else ('#edf2f8','#ffffff','#183251','#dce5ef','#1168d8')
        self.accent = accent
        dense=getattr(self,'dense',False)
        self.setStyleSheet(f"""
        QWidget {{color:{ink};background:transparent;}}
        Window,QDialog,#base {{background:{bg};}}
        #card,QTextBrowser {{background:{card};border:1px solid {line};border-radius:10px;}}
        #rail {{background:#102d50;}}
        #rail * {{color:#e0efff;}}
        #heading {{font-size:{14 if dense else 17}px;font-weight:bold;}}
        QPlainTextEdit {{background:{bg};border:0;padding:6px;}}
        QLineEdit,QSpinBox,QDoubleSpinBox,QTableWidget,QTabWidget::pane {{background:{card};border:1px solid {line};border-radius:6px;padding:5px;}}
        QTableWidget {{gridline-color:{line};alternate-background-color:{bg};selection-background-color:#1464cd;selection-color:white;}}
        QHeaderView::section,QTabBar::tab {{background:{bg};color:{ink};border:0;padding:8px;}}
        QTabBar::tab:selected {{background:#1464cd;color:white;}}
        QToolTip {{background:{card};color:{ink};padding:6px;border:1px solid {line};}}
        QComboBox:focus,QLineEdit:focus,QPushButton:focus,QDoubleSpinBox:focus,QSpinBox:focus {{border:1px solid {accent};}}
        QPushButton:pressed {{background:#0c4f9b;color:white;}}
        QPushButton:disabled {{color:#8394aa;}}
        QPushButton,QComboBox {{padding:{2 if dense else 6}px {4 if dense else 8}px;border:1px solid {line};border-radius:6px;}}
        QMenu {{background:{card};color:{ink};}} QMenu::item:selected {{background:#1464cd;color:white;}}
        QComboBox QAbstractItemView {{background:{card};}}
        QListWidget {{border:none;outline:none;}}
        QListWidget::item {{padding:12px 6px;border-radius:6px;}}
        QPushButton:hover,QListWidget::item:hover {{background:#3475ac;color:white;}}
        QListWidget::item:selected,#active {{background:#1464cd;color:white;}}
        QTextBrowser {{padding:24px;font-size:16px;}}
        """)
        for val,color in zip(self.metrics,[accent,'#ef8b31' if self.dark else '#c15c09']):
            val.setStyleSheet(f'color:{color};font-size:{18 if dense else 26}px;font-weight:bold')
        for p in [self.chart,self.trend,self.devices.plot]:
            p.setBackground(card)
            for axis in ['left','bottom']:
                a = p.getAxis(axis)
                a.setPen('#8194ae')
                a.setTextPen(ink)
        self.render()

    def variable_key(self):
        group=self.group.currentData()
        return group,tuple((r.path.name,r.digest) for r in self.data[group])

    def variable(self):
        return self.variables.get(self.variable_key(),('','',{}))

    def set_variable(self,name,unit,values):
        old_name,old_unit,old=self.variable()
        merged=old.copy() if (name,unit)==(old_name,old_unit) else {}
        for r in self.sources:
            merged.pop(r.path.name,None)
        merged.update(values)
        self.variables[self.variable_key()]=(name,unit,merged)

    def signal_name(self):
        return self.channel.currentText()

    def signal_unit(self):
        return self.units.currentText()

    def switch_channel(self):
        self.units.blockSignals(True)
        self.units.setCurrentText(self.sources[0].units[self.channel.currentIndex()])
        self.units.blockSignals(False)
        self.change_analysis()

    def change_analysis(self,*_):
        if not self.sources:
            return
        i=max(0,self.files.currentRow())
        self.reprocess()
        self.files.setCurrentRow(i)

    def select_frames(self,indices,current):
        batch=self.data[self.group.currentData()]
        if self.tracks:
            target=self.track_key(tuple((batch[i].path.name,batch[i].digest) for i in indices))
            picks={self.indices[int(i)]:v for i,v in self.tracks.picks.items()}
            prior=self.track_settings.get(target,{}).get('picks',{})
            for j,v in prior.items():
                if indices[int(j)] not in self.indices:
                    picks[indices[int(j)]]=v
            self.track_settings[target]=dict(cfg=self.tracks.cfg,process=self.tracks.process,peak=self.tracks.peak,use_filtered=self.tracks.use_filtered,
                picks={str(j):picks[i] for j,i in enumerate(indices) if i in picks})
        if self.tracks:
            self.track_settings[self.track_key()]=self.tracks.settings()
        self.indices=indices
        self.sources=[batch[i] for i in indices]
        view=self.inspector.view.currentIndex()
        self.reprocess()
        self.files.setCurrentRow(indices.index(current) if current in indices else 0)
        self.inspector.view.setCurrentIndex(view)
        self.status.setText(f'已选 {len(indices)} / {len(batch)} 帧 · 已重新分析，请复核轨迹编号和参考帧')

    def reload(self):
        self.sources=self.data[self.group.currentData()]
        self.indices=list(range(len(self.sources)))
        self.channel.blockSignals(True)
        self.channel.clear()
        self.channel.addItems(self.sources[0].labels)
        self.channel.blockSignals(False)
        self.units.blockSignals(True)
        self.units.setCurrentText(self.sources[0].units[0])
        self.units.blockSignals(False)
        self.polarity.blockSignals(True)
        self.polarity.setCurrentIndex(0)
        self.polarity.blockSignals(False)
        self.profile.blockSignals(True)
        self.profile.setCurrentText(AUTO)
        self.profile.blockSignals(False)
        self.group.setToolTip(self.group.currentText())
        self.profile.setToolTip('通用分析支持多通道寻峰和寻谷，切换到仅看原谱可关闭特征提取。')
        self.reprocess()

    def reprocess(self,*_):
        self.ref = None
        self.files.clear()
        self.windows=[]
        self.inspector.reset()
        self.tracks=None
        generic=self.profile.currentText()==AUTO
        self.polarity.setVisible(generic)
        self.channel.setEnabled(len(self.sources[0].traces)>1)
        j=self.channel.currentIndex()
        projected=[replace(r,traces=(r.traces[j],),labels=(self.signal_name(),),units=(self.signal_unit(),)) for r in self.sources]
        if generic:
            settings=dict(self.track_settings.get(self.track_key(),{}),peak=bool(self.polarity.currentIndex()),mapping=[])
            self.tracks=Tracks(projected,settings)
            self.seq=self.tracks.sequence()
        else:
            self.seq=prepare(projected,'仅回放',self.windows)
        for k in (6,7,8):
            enabled=generic
            self.trends.metric.model().item(k).setEnabled(enabled)
            self.trends.metric.view().setRowHidden(k,not enabled)
            if not enabled and self.trends.metric.currentIndex()==k:
                self.trends.metric.setCurrentIndex(0)
        self.subset=len(self.sources)!=len(self.data[self.group.currentData()])
        self.inspector.choose.setText(f'选帧 {len(self.seq)}' if self.subset else '选帧')
        self.track_button.setVisible(self.tracks is not None)
        self.chart.setToolTip('Ctrl 单击切换最近轨迹 · Shift 单击补选' if self.tracks else '')
        prefix,n=('P',self.tracks.count) if self.tracks else ('P',0)
        self.inspector.focus.blockSignals(True)
        self.inspector.focus.clear()
        self.inspector.focus.addItems(['全谱']+[prefix+str(k+1) for k in range(n)])
        self.inspector.focus.blockSignals(False)
        self.trends.reset_tracks(prefix,n)
        self.files.addItems([f[0] for f in self.seq])
        for idx,f in enumerate(self.seq):
            item = self.files.item(idx)
            item.setToolTip(f[4])
            if f[4] not in ['两法一致','仅回放','模型设定','全谱跟踪']:
                item.setText('!   '+f[0])
        self.seek.setRange(0,len(self.seq)-1)
        self.files.setCurrentRow(0)
        self.render()

    def set_reference(self):
        i = self.files.currentRow()
        if i>=0 and (self.seq[i][4]=='两法一致' or (self.tracks and self.tracks.frames[i])):
            self.ref = i
            self.render()

    def scope(self):
        label=self.group.currentData()+' / '+self.profile.currentText()
        if self.tracks:
            label+=' / '+self.mapping_label()+' / '+hashlib.sha256(dump(self.tracks.settings()).encode()).hexdigest()[:12]
        if self.subset:
            label+=' / 选帧 '+','.join(str(i+1) for i in self.indices)
        return label

    def mapping_label(self):
        return f'{self.signal_name()} {self.signal_unit()} · {self.polarity.currentText()} · '+('处理谱' if self.tracks.use_filtered else '原谱')

    def peaks(self,i):
        if self.tracks:
            return {k:d.nm for k,d in self.tracks.frames[i].items()}
        return dict(enumerate(self.seq[i][3]))

    def track_key(self,key=None):
        return (self.group.currentData(),key or self.frame_key(),self.channel.currentIndex(),
                self.polarity.currentIndex(),self.signal_unit(),self.sources[0].schema)

    def frame_key(self):
        return tuple((r.path.name,r.digest) for r in self.sources)

    def manual(self,delta):
        self.seek.setValue(self.seek.value()+delta)

    def render(self,*_):
        i = self.files.currentRow()
        if i<0 or not hasattr(self,'accent') or i>=len(self.seq):
            return
        self.seek.setValue(i)
        f = self.seq[i]
        name,x,channels,z,state = f[:5]
        j = 0
        if j>=len(channels):
            return
        self.counter.setText(f'{i+1} / {len(self.seq)}')
        self.info.setToolTip(f'{name} · {len(x)} 点')
        self.info.setText((f'#{self.indices[i]+1} ' if self.subset else '')+f'{name[:16]} · {len(x)} 点')
        self.caption.setText(('本地原谱    /    ')+['归一化光谱 C','输出光谱 A','参考光谱 B'][j])
        p = self.chart
        p.clear()
        p.setLabel('bottom','波长  (nm)')
        p.setLabel('left',self.signal_unit())
        p.plot(x,channels[j],pen=pg.mkPen(self.accent,width=1.6))
        if not j:
            for k,v in self.peaks(i).items():
                y = self.inspector.marker(i,k,v)
                color=self.trends.color(k)
                if self.tracks and not self.trends.checks[k].isChecked():
                    color='#8e9caf'
                p.plot([v],[y],pen=None,symbol='o',symbolBrush=color,symbolPen=None,symbolSize=8)
                tag = pg.TextItem(('P' if self.tracks else 'D')+str(k+1),color=color,anchor=(0.5,0 if self.tracks and self.tracks.peak else 1))
                p.addItem(tag)
                tag.setPos(v,y)
        p.setXRange(x.min(),x.max(),padding=.01)
        p.setYRange(min(channels[j]),max(channels[j]),padding=.14)
        self.inspector.draw(i,j)
        self.state.setText('仅看原谱')
        self.quality.setText(state.replace("仅回放","仅看原谱"))
        good=state in ('两法一致','模型设定','仅回放','全谱跟踪')
        self.quality.setStyleSheet('border-radius:5px;padding:6px 8px;font-weight:bold;'+
            ('background:#d8f4ec;color:#076452' if good else 'background:#ffedcc;color:#934713'))
        if self.tracks:
            frame=self.tracks.frames[i]
            self.state.setText(f'{self.polarity.currentText()} · {len(frame)}')
            self.quality.setText(state if state!='全谱跟踪' else f'候选 {len(frame)} · 一致 {sum(d.status=="两法一致" for d in frame.values())}')
            self.quality.setToolTip(self.mapping_label())
            summary=[f'P{k+1}　{d.nm:.4f} nm　{d.db:.5g} {self.signal_unit()}　{d.status}' for k,d in frame.items()]
            self.values.setToolTip('\n'.join(summary))
            short=[f'P{k+1}   {d.nm:.3f}   {d.db:.4g}' for k,d in frame.items()]
            limit=5 if getattr(self,'dense',True) else 9
            if len(short)>limit:
                short=short[:limit-1]+[f'另 {len(short)-limit+1} 条 · 查看特征']
            self.values.setText('\n'.join(short) or '本帧未检出特征')
        else:
            self.values.setText('未启用特征提取')
            self.note.setText(self.signal_name()+' · '+self.signal_unit())
            self.quality.setToolTip('')
            self.values.setToolTip('')
        self.reference.setVisible(bool(self.profile.currentIndex()))
        self.reference.setEnabled(bool(self.tracks.frames[i]) if self.tracks else state=='两法一致')
        self.reference.setText('设为参考' if self.ref is None else '参考 '+self.seq[self.ref][0][:14]+' · 重设')
        self.trends.draw(i)
        generic=bool(self.tracks)
        for widget in self.metric_titles:
            widget.parentWidget().setVisible(bool(self.profile.currentIndex()))
        if generic:
            label,unit,values=self.variable()
            self.metric_titles[0].setText(label[:8] or '实验变量')
            self.metrics[0].setText(f'{values[name]:.5g} {unit[:8]}' if name in values else '—')
            self.metric_titles[0].setToolTip(label+' ('+unit+')')
            self.metric_titles[1].setText('特征数')
            self.metrics[1].setText(str(len(frame)))
            self.metrics[1].setToolTip('')
            if self.trends.fit_rows:
                row=self.trends.fit_rows[1]
                self.metrics[1].setText(f'{row[5]:.5g}')
                self.metric_titles[1].setText(row[3]+' · '+row[6][:12])
                self.metrics[1].setToolTip(row[6])
            self.note.setStyleSheet('')
            self.note.setText(self.mapping_label()+f'\nλ (nm)    I ({self.signal_unit()})')


    def export(self):
        path,_ = QFileDialog.getSaveFileName(self,'导出当前序列','谷位记录.csv','CSV (*.csv)')
        if path:
            try:
                self.save(path)
            except FileExistsError:
                QMessageBox.warning(self,'文件已存在','为保护原谱，请另选新文件名。')
            except OSError as err:
                QMessageBox.warning(self,'导出失败',str(err))

    def snapshot(self):
        stamp=datetime.now().astimezone().isoformat(timespec='seconds')
        if self.tracks:
            label,unit,values=self.variable()
            options=dict(channel=self.channel.currentIndex(),unit=self.signal_unit(),
                         schema=self.sources[0].schema,metric=self.trends.metric.currentIndex(),
                         response=self.trends.yaxis.actions().index(self.trends.yaxis.checkedAction()),
                         residual=self.trends.errors.isChecked(),
                         checked=[k for k,c in enumerate(self.trends.checks) if c.isChecked()])
            rows=[['来源','编号','状态','版本','定位配置','方法','参考文件','快照时间','通道','信号单位',
                   'SHA256','物理量','单位','数值','特征数','读数来源','全谱配置_json','全谱轨迹_json','分析设置_json','原批次序号']]
            ref=self.seq[self.ref][0] if self.ref is not None else ''
            for i,(r,f) in enumerate(zip(self.sources,self.seq)):
                rows.append([self.group.currentData(),f[0],f[4],VERSION,AUTO,self.polarity.currentText(),
                    ref,stamp,self.signal_name(),self.signal_unit(),r.digest,label,unit,values.get(f[0],''),
                    len(self.tracks.frames[i]),'处理谱' if self.tracks.use_filtered else '原谱',
                    dump(self.tracks.settings()),dump(self.tracks.detail(i)),dump(options),self.indices[i]+1])
            return rows
        options=dump(dict(channel=self.channel.currentIndex(),unit=self.signal_unit(),schema=self.sources[0].schema))
        rows=[['来源','编号','状态','版本','定位配置','方法','参考文件','快照时间','通道','信号单位',
               'SHA256','物理量','单位','数值','特征数','读数来源','分析设置_json','原批次序号']]
        for i,(r,f) in enumerate(zip(self.sources,self.seq)):
            rows.append([self.group.currentData(),f[0],f[4],VERSION,'仅看原谱','仅看原谱','',stamp,
                         self.signal_name(),self.signal_unit(),r.digest,'','','','','原谱',options,self.indices[i]+1])
        return rows

    def save(self,path):
        export_rows(path,self.snapshot())

    def archive(self):
        label=(self.variable()[0]+' / '+self.mapping_label()) if self.tracks else '仅看原谱 / '+self.signal_name()
        try:
            idx=self.store.add('run',self.scope(),label,self.snapshot())
            self.status.setText(f'已存档 #{idx}   ·   {len(self.seq)} 帧   ·   在「历史记录」查看或导出')
        except (sqlite3.Error,ValueError) as exc:
            QMessageBox.warning(self,'存档失败',str(exc))

    def restore(self,rows):
        frames=[dict(zip(rows[0],row)) for row in rows[1:]]
        first=frames[0]
        if first['方法']=='模拟':
            raise ValueError('旧模拟记录可在历史中查看或导出，轻量版不提供模拟复算。')
        if first.get('定位配置') not in (AUTO,'全谱寻谷','仅看原谱','仅回放'):
            raise ValueError('旧模板记录仅供查看和导出')
        src=first['来源']
        ids=[(r['编号'],r['SHA256']) for r in frames]
        batch=self.data.get(src,[])
        indices=([int(r['原批次序号'])-1 for r in frames] if '原批次序号' in first
                 else list(range(len(batch))))
        if (not batch or indices!=sorted(set(indices)) or min(indices)<0 or max(indices)>=len(batch)
            or ids!=[(batch[i].path.name,batch[i].digest) for i in indices]):
            raise ValueError('原谱目录、文件名或哈希不匹配。请先打开存档时的数据根目录。')
        selected=[batch[i] for i in indices]
        if any(hashlib.sha256(s.path.read_bytes()).hexdigest()!=s.digest for s in selected):
            raise ValueError('磁盘原谱已变化，请重新扫描数据目录')
        generic=first['定位配置'] in (AUTO,'全谱寻谷')
        if first['方法']=='四谷反演' or (generic and json.loads(first['全谱配置_json']).get('mapping')):
            raise ValueError('旧四谷映射及反演记录仅供查看和导出')
        profile=self.profile.findText(AUTO if generic else first['定位配置'].replace('仅回放','仅看原谱'))
        if profile<0:
            raise ValueError('当前版本不支持此方法或模板')
        options=json.loads(first.get('分析设置_json','{}'))
        if options.get('schema','')!=selected[0].schema:
            raise ValueError('请按存档时的列映射重新打开目录')
        self.group.setCurrentIndex(self.group.findData(src))
        self.indices,self.sources=indices,selected
        config=json.loads(first['全谱配置_json']) if generic else {}
        for field,index in [(self.channel,options.get('channel',0)),(self.polarity,int(config.get('peak',False))),
                            (self.profile,profile)]:
            field.blockSignals(True)
            field.setCurrentIndex(index)
            field.blockSignals(False)
        self.units.blockSignals(True)
        self.units.setCurrentText(options.get('unit',selected[0].units[0]))
        self.units.blockSignals(False)
        if generic:
            self.track_settings[self.track_key()]=config
            self.set_variable(first.get('物理量',''),first.get('单位',''),
                {r['编号']:float(r['数值']) for r in frames if r.get('数值','')!=''})
        self.reprocess()
        if generic:
            self.trends.metric.setCurrentIndex(options.get('metric',0))
            self.trends.yaxis.actions()[options.get('response',0)].setChecked(True)
            self.trends.errors.setChecked(options.get('residual',False))
            if 'checked' in options:
                for k,action in enumerate(self.trends.checks):
                    action.blockSignals(True)
                    action.setChecked(k in options['checked'])
                    action.blockSignals(False)
        self.ref=next((i for i,r in enumerate(frames) if r['编号']==first['参考文件'] and (generic or self.seq[i][4]=='两法一致')),None)
        self.nav.setCurrentRow(0)
        self.files.setCurrentRow(self.ref or 0)
        self.render()
        self.status.setText('已载入复算 · 原始历史快照保持不变')

    def jump(self,url):
        self.group.setCurrentIndex(int(url.path()))
        self.nav.setCurrentRow(0)

    def page(self,i):
        if i==0:
            self.stack.setCurrentWidget(self.workspace if self.seq else self.empty)
            self.render()
            return
        self.stack.setCurrentIndex(i)
        if i==3:
            self.settings.load(self.journal.prefs)
        if i==1:
            content='本地光谱目录'
            for idx,(group,seq) in enumerate(self.data.items()):
                content += f'<p><a href="batch:{idx}">{escape(group)}</a>　{len(seq)} 份</p>'
            content += '<hr>已跳过'+''.join(f'<p>{escape(str(p.name))}　{escape(reason)}</p>' for p,reason in self.rejected)
            self.details.setHtml(content)
            self.history.refresh()

if __name__=='__main__':
    app = QApplication(sys.argv)
    app.setFont(QFont('Microsoft YaHei UI',10))
    from branding import launch_screen
    splash=launch_screen(app,VERSION) if '--smoke-test' not in sys.argv else None
    win = Window()
    win.show()
    if splash:
        splash.finish(win)
    sys.exit(app.exec())
