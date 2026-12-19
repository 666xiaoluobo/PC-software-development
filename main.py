from tracking import Tracks,AUTO
import track_ui
from trends import Trends
from catalog import Register,Catalog
from quality import assess
from evidence import choose_archive
from presentation import Demo
import sys
from workbench import Devices,Compare
from symbols import icon
from PySide6.QtCore import QSize
import json
from monitoring import Journal, Settings, Alarms, Simulation, issues
from inspection import Inspector
import sqlite3
import hashlib
from datetime import datetime
from editors import Calibration, History, TemperatureEditor
from records import Store, offset, export_rows, dump
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
import pyqtgraph as pg
from spectra import ROOT, simulate, prepare, scan, np
from PySide6.QtCore import QThread
from PySide6.QtGui import QShortcut, QKeySequence
from pathlib import Path
from html import escape
import os
from analysis_core import VERSION, PROFILES, COEFF, solve

class Loader(QThread):
    def run(self):
        try:
            self.result = scan(self.root)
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
        self.setWindowTitle('光纤温湿度监测系统  ·  离线版 V'+VERSION)
        area = self.screen().availableGeometry()
        self.setMinimumSize(920,480)
        self.resize(min(1440,area.width()-18),min(880,area.height()-48))
        self.store=Store()
        self.register=Register(self.store.db)
        self.cal_id=0
        self.k=None
        self.temps={}
        self.session_temps={}
        self.data = {}
        self.rejected = []
        self.worker = None
        self.journal=Journal(self.store)
        self.sim_config=self.journal.prefs['sim'].copy()
        self.model=simulate(self.sim_config)
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda:self.step(1))
        self.dark=self.journal.prefs['dark']
        self.sim = True
        root = QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        side = panel(root,name='rail')
        title(side,'光纤传感')
        side.addSpacing(10)
        self.nav = QListWidget()
        self.nav.setFixedWidth(130)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setIconSize(QSize(21,21))
        for key,label in zip(['monitor','play','wave','sliders','clock','plug','settings','warning','bars','clock'],
                             ['监测主页','实验回放','光谱分析','参数标定','历史数据','设备管理','系统设置','报警管理','算法对比','实验台账']):
            self.nav.addItem(QListWidgetItem(icon(key),'  '+label))
        side.addWidget(self.nav)
        self.demo_button=button('答辩演示  F5',self.show_demo)
        self.demo_button.setObjectName('active')
        side.addWidget(self.demo_button)
        self.rail=side.parentWidget()
        self.badge=button('报警记录',lambda:self.nav.setCurrentRow(7))
        side.addWidget(self.badge)
        side.addWidget(QLabel('  LOCAL    /    V'+VERSION))
        body = panel(root,1,name='base')
        head = panel(body,horizontal=True)
        self.brand=title(head,'光纤温湿度监测系统')
        head.addStretch()
        self.local = button('实验回放',lambda:self.mode(False))
        self.fake = button('模拟采集',lambda:self.mode(True))
        self.open_button = button('打开目录',self.open_root)
        head.addWidget(self.open_button)
        head.addWidget(self.local)
        head.addWidget(self.fake)
        head.addWidget(button('实验报告',self.export_report))
        head.addWidget(button('材料归档',lambda:choose_archive(self)))
        head.addWidget(button('切换主题',self.theme))
        head.addWidget(button('全屏 / F11',self.full))
        self.stack = QStackedWidget()
        body.addWidget(self.stack,1)
        main = QWidget()
        self.stack.addWidget(main)
        mid = QHBoxLayout(main)
        mid.setContentsMargins(0,0,0,0)
        seq = panel(mid)
        self.drawer = seq.parentWidget()
        self.drawer.setFixedWidth(192)
        title(seq,'实验序列')
        self.files = QListWidget()
        seq.addWidget(self.files)
        self.plots=plots=QVBoxLayout()
        mid.addLayout(plots,1)
        bar = panel(plots,horizontal=True)
        bar.addWidget(button('☰  序列',lambda:self.drawer.setVisible(self.drawer.isHidden())))
        self.group = QComboBox()
        self.group.setMinimumContentsLength(8)
        self.group.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.group.setMaximumWidth(340)
        self.group.view().setMinimumWidth(530)
        self.group.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.group.setMaxVisibleItems(14)
        bar.addWidget(self.group,2)
        self.sim_button=button('模拟参数',self.configure_model)
        bar.addWidget(self.sim_button)

        self.info = QLabel()
        self.info.setMinimumWidth(120)
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        bar.addWidget(self.info,1)
        self.channel = QComboBox()
        self.channel.addItems(['C   归一化','A   输出','B   参考'])
        bar.addWidget(self.channel)
        self.methods = panel(plots,horizontal=True)
        self.profile = QComboBox()
        self.profile.addItems([*PROFILES,AUTO])
        self.tracks=None
        self.track_settings={}
        self.algorithm = QComboBox()
        self.algorithm.addItems(['仅寻谷','整批温差补偿','四谷反演','逐帧温度补偿'])
        self.dt = QDoubleSpinBox()
        self.dt.setRange(-100,100)
        self.dt.setPrefix('整批 ΔT ')
        self.dt.setSuffix(' °C')
        self.reference = button('设为参考',self.set_reference)
        for control in [self.profile,self.algorithm,self.dt,self.reference]:
            self.methods.addWidget(control)
        self.temp_button=button('温度表',self.edit_temperatures)
        self.methods.addWidget(self.temp_button)
        self.methods.addStretch()
        self.profile.currentIndexChanged.connect(self.reprocess)
        self.algorithm.currentIndexChanged.connect(self.update_method)
        self.dt.valueChanged.connect(self.render)
        self.ref = None
        box = panel(plots,5)
        self.inspector=Inspector(self)
        box.addWidget(self.inspector)
        heading=QHBoxLayout()
        box.addLayout(heading)
        self.caption=title(heading,'')
        heading.setStretch(0,1)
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
        self.play = button('播放',self.toggle)
        self.play.setIcon(icon('play','#ffffff'))
        self.play.setObjectName('active')
        ctrl.addWidget(self.play)
        ctrl.addWidget(button('下一帧',lambda:self.manual(1)))
        self.seek = QSlider(Qt.Horizontal)
        ctrl.addWidget(self.seek,1)
        self.counter = QLabel()
        ctrl.addWidget(self.counter)
        self.speed = QComboBox()
        self.speed.addItems(['0.5×','1×','2×','4×'])
        self.speed.setCurrentIndex(self.journal.prefs['speed'])
        self.speed.currentIndexChanged.connect(self.update_interval)
        self.update_interval()
        ctrl.addWidget(self.speed)
        ctrl.addWidget(button('存档',self.archive))
        ctrl.addWidget(button('导出',self.export))
        right = QVBoxLayout()
        mid.addLayout(right)
        self.metrics = []
        self.metric_titles=[]
        for name in ['湿度变化   ΔRH','温度变化   ΔT']:
            box = panel(right)
            box.parentWidget().setFixedWidth(235)
            self.metric_titles.append(title(box,name))
            val = QLabel()
            self.metrics.append(val)
            box.addWidget(val)
        box = panel(right,1)
        self.diagnostics=box.parentWidget()
        state_row=QHBoxLayout()
        box.addLayout(state_row)
        self.state=title(state_row,'')
        self.track_button=button('选谷与参数',lambda:track_ui.edit(self))
        self.track_button.setToolTip('Ctrl 单击 C 光谱选择轨迹，Shift 单击人工补谷。可配置四谷映射。')
        state_row.addWidget(self.track_button)
        self.quality=QLabel()
        self.quality.setWordWrap(True)
        box.addWidget(self.quality)
        self.values = QLabel()
        self.values.setMinimumWidth(1)
        self.values.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        box.addWidget(self.values)
        self.residual=QLabel()
        self.residual.setWordWrap(True)
        box.addWidget(self.residual)
        box.addStretch()
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        box.addWidget(self.note)
        self.cal_button=button('参数标定',lambda:self.nav.setCurrentRow(3))
        box.addWidget(self.cal_button)
        box.addWidget(button('双谷与四谷对比  ›',lambda:self.nav.setCurrentRow(8)))
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.anchorClicked.connect(self.jump)
        self.calibration=Calibration(self)
        self.history=History(self)
        self.devices=Devices(self)
        self.compare=Compare(self)
        self.settings=Settings(self)
        self.alarms=Alarms(self)
        self.catalog=Catalog(self)
        for page in [self.calibration,self.history,self.devices,self.settings,self.alarms,self.compare,self.catalog]:
            self.stack.addWidget(page)
        self.files.currentRowChanged.connect(self.render)
        self.seek.valueChanged.connect(self.files.setCurrentRow)
        self.channel.currentIndexChanged.connect(self.render)
        self.group.currentIndexChanged.connect(self.reload)
        self.nav.currentRowChanged.connect(self.page)
        self.nav.setCurrentRow(0)
        self.mode(True)
        self.theme(False)
        self.demo_shortcut=QShortcut(QKeySequence('F5'),self)
        self.demo_shortcut.activated.connect(self.show_demo)
        self.keys = []
        for key,cmd in [('Space',self.toggle),('Ctrl+Right',lambda:self.manual(1)),('Ctrl+Left',lambda:self.manual(-1)),('Ctrl+O',self.open_root),('Ctrl+E',self.export),('Ctrl+P',self.export_report)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(lambda fn=cmd: fn() if self.stack.currentIndex()==0 or fn in (self.open_root,self.export_report) else None)
            self.keys.append(shortcut)
        self.seek.sliderPressed.connect(self.stop)
        self.files.itemClicked.connect(lambda _:self.stop())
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
        if '--report-test' in sys.argv:
            from reporting import generate
            generate(self,self.store.path.parent/'test.pdf')
        if '--smoke-test' in sys.argv:
            QTimer.singleShot(300,self.close)

    def show_demo(self):
        self.stop()
        dialog=Demo(self)
        dialog.setWindowState(Qt.WindowFullScreen)
        dialog.exec()
        dialog.deleteLater()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_workspace()

    def fit_workspace(self):
        if not hasattr(self,'calibration'):
            return
        compact=self.width()<1360 or self.height()<800
        self.brand.setText('光纤监测' if compact else '光纤温湿度监测系统')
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
            layout=self.calibration.layout()
            layout.setContentsMargins(*((9,5,9,5) if small else (24,20,24,20)))
            layout.setSpacing(4 if small else 14)
            self.calibration.grid.setMinimumHeight(110 if small else 145)
            for plot in (self.chart,self.trend):
                plot.setMinimumHeight(88 if small else 100)
            self.theme(False)
        self.nav.setIconSize(QSize(17,17) if small else QSize(21,21))
        self.nav.setFixedWidth(116 if compact else 130)
        self.files.setStyleSheet("QListWidget::item {padding:5px 3px;}" if small else "")
        self.nav.setStyleSheet('QListWidget::item {padding:3px 2px;}' if small else 'QListWidget::item {padding:6px 3px;}' if compact else '')
        self.drawer.setFixedWidth(98 if self.width()<1100 else 135 if compact else 192)

    def export_report(self):
        self.stop()
        filename='模拟报告' if self.sim else '实验回放报告'
        path,_=QFileDialog.getSaveFileName(self,'导出当前整批 PDF',filename+'.pdf','PDF (*.pdf)')
        if not path:
            return
        if not path.lower().endswith('.pdf'):
            path+='.pdf'
        try:
            from reporting import generate
            generate(self,path)
            self.status.setText('报告已保存 · '+path)
        except Exception as exc:
            QMessageBox.warning(self,'报告生成失败',str(exc))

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
        self.stop()
        path=QFileDialog.getExistingDirectory(self,'选择本地光谱根目录')
        if path:
            self.load_root(Path(path))

    def load_root(self,root,sync=False):
        self.open_button.setEnabled(False)
        self.status.setText('正在读取光谱…')
        self.worker=Loader(self)
        self.worker.root=root
        if sync:
            self.worker.run()
            self.loaded()
        else:
            self.worker.finished.connect(self.loaded)
            self.worker.start()

    def loaded(self):
        self.open_button.setEnabled(True)
        data,rejected=self.worker.result
        if not data:
            self.status.setText(f'未找到四列光谱 · 跳过 {len(rejected)} 份 · 保留当前数据，请重新打开目录')
            return
        self.stop()
        self.data,self.rejected=data,rejected
        self.register.load(data)
        self.group.blockSignals(True)
        self.group.clear()
        for name,items in data.items():
            self.group.addItem(f'{name.removeprefix("MI湿度/MI湿度/")}   ({len(items)})',name)
        self.group.setCurrentIndex(next((i for i,g in enumerate(data) if g.endswith('厚sio2/湿度-上升')),0))
        self.group.blockSignals(False)
        self.seq=[]
        self.mode(False)
        self.status.setText(f'本地索引   {len(data)} 批  /  {sum(map(len,data.values()))} 份    ·    跳过 {len(rejected)} 份    |    空格 播放    Ctrl + ← / → 切帧    Ctrl + E 导出')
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
            if self.nav.currentRow()==6:
                self.settings.theme.setCurrentIndex(int(self.dark))
        bg,card,ink,line,accent = ('#101923','#172536','#e4f0fc','#344659','#51e3ce') if self.dark else ('#edf2f8','#ffffff','#183251','#dce5ef','#1168d8')
        self.accent = accent
        if hasattr(self.calibration,'n'):
            self.calibration.draw()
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
        for p in [self.chart,self.trend,self.devices.plot,self.compare.chart]:
            p.setBackground(card)
            for axis in ['left','bottom']:
                a = p.getAxis(axis)
                a.setPen('#8194ae')
                a.setTextPen(ink)
        self.render()

    def update_interval(self,*_):
        period=self.sim_config['period'] if self.sim else 1000
        self.timer.setInterval(round(period*2/(2**self.speed.currentIndex())))

    def configure_model(self):
        self.stop()
        dialog=Simulation(self)
        if dialog.exec():
            self.sim_config=dialog.config()
            self.journal.save(sim=self.sim_config)
            self.model=simulate(self.sim_config)
            self.reload()

    def mode(self,sim):
        if not sim and not self.data:
            self.open_root()
            return
        if sim==self.sim and getattr(self,'seq',None):
            self.nav.setCurrentRow(0)
            return
        self.files.clear()
        self.sim = sim
        self.nav.setCurrentRow(0)
        self.sim_button.setVisible(sim)
        self.group.setVisible(not sim)
        self.channel.setCurrentIndex(0)
        self.channel.setVisible(not sim)
        for b,on in [(self.local,not sim),(self.fake,sim)]:
            b.setStyleSheet('background:#1165cd;color:white' if on else '')
        self.reload()

    def select_frames(self,indices,current):
        self.stop()
        batch=self.data[self.group.currentData()]
        if self.tracks:
            target=(self.group.currentData(),tuple((batch[i].path.name,batch[i].digest) for i in indices))
            picks={self.indices[int(i)]:v for i,v in self.tracks.picks.items()}
            prior=self.track_settings.get(target,{}).get('picks',{})
            for j,v in prior.items():
                if indices[int(j)] not in self.indices:
                    picks[indices[int(j)]]=v
            self.track_settings[target]=dict(cfg=self.tracks.cfg,process=self.tracks.process,
                picks={str(j):picks[i] for j,i in enumerate(indices) if i in picks})
        old=self.temp_key()
        if self.tracks:
            self.track_settings[self.track_key()]=self.tracks.settings()
        self.indices=indices
        self.sources=[batch[i] for i in indices]
        new=self.temp_key()
        for store in (self.session_temps,self.trends.inputs):
            saved=store.setdefault(new,{})
            saved.update({name:store[old][name] for name,_ in new if name in store.get(old,{})})
        self.temps=self.session_temps[new]
        view=self.inspector.view.currentIndex()
        self.reprocess()
        self.files.setCurrentRow(indices.index(current) if current in indices else 0)
        self.inspector.view.setCurrentIndex(view)
        self.status.setText(f'已选 {len(indices)} / {len(batch)} 帧 · 已重新分析，请复核轨迹编号和参考帧')

    def reload(self):
        self.stop()
        self.sources=[] if self.sim else self.data[self.group.currentData()]
        self.indices=list(range(len(self.model if self.sim else self.sources)))
        self.temps={} if self.sim else self.session_temps.get(self.temp_key(),{})
        self.methods.parentWidget().setVisible(not self.sim)
        if self.sim:
            c=self.sim_config
            self.sim_button.setText(f"模拟参数  ·  {c['wave']}  /  {c['period']} ms  /  {c['fault']}")
        self.profile.blockSignals(True)
        self.profile.setCurrentIndex(0 if self.sim else len(PROFILES))
        self.profile.blockSignals(False)
        self.group.setToolTip(self.group.currentText())
        self.profile.setToolTip('全谱寻谷独立检测各谷。固定模板沿用第五章窗口。切换会清除参考帧。')
        self.reprocess()

    def reprocess(self,*_):
        self.stop()
        self.ref = None
        self.cal_id=0
        self.k=None
        self.files.clear()
        self.algorithm.setCurrentIndex(0)
        self.dt.setValue(0)
        self.windows=[]
        self.inspector.reset()
        self.update_interval()
        self.tracks=None
        if not self.sim and self.profile.currentText()==AUTO:
            self.tracks=Tracks(self.sources,self.track_settings.get(self.track_key()))
            self.seq=self.tracks.sequence()
        else:
            self.seq = self.model if self.sim else prepare(self.sources,self.profile.currentText(),self.windows)
        self.inspector.choose.setVisible(not self.sim)
        self.subset=not self.sim and len(self.sources)!=len(self.data[self.group.currentData()])
        self.inspector.choose.setText(f'选帧 {len(self.seq)}' if self.subset else '选帧')
        self.track_button.setVisible(self.tracks is not None)
        self.algorithm.setEnabled(not self.tracks or bool(self.tracks.mapping))
        self.chart.setToolTip('Ctrl 单击切换最近轨迹 · Shift 单击补谷' if self.tracks else '')
        prefix,n=('P',self.tracks.count) if self.tracks else ('D',4)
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
        self.update_method()

    def update_method(self,*_):
        self.temp_button.setVisible(self.algorithm.currentIndex()==3)
        self.dt.setVisible(self.algorithm.currentIndex()==1)
        self.dt.setToolTip('相对参考帧的已知温差，整批非参考帧共用。参考帧温差为零。')
        self.render()

    def set_reference(self):
        self.stop()
        i = self.files.currentRow()
        if i>=0 and self.seq[i][4]=='两法一致':
            self.ref = i
            self.render()

    def scope(self):
        label='模拟' if self.sim else self.group.currentData()+' / '+self.profile.currentText()
        if self.tracks:
            label+=' / '+self.mapping_label()+' / '+hashlib.sha256(dump(self.tracks.settings()).encode()).hexdigest()[:12]
        if self.subset:
            label+=' / 选帧 '+','.join(str(i+1) for i in self.indices)
        return label

    def mapping_label(self):
        return ' '.join(f'D{j+1}=P{k+1}' for j,k in enumerate(self.tracks.mapping)) or '未映射'

    def peaks(self,i):
        if self.tracks:
            return {k:d.nm for k,d in self.tracks.frames[i].items()}
        return dict(enumerate(self.seq[i][3]))

    def hashes(self):
        return [r.digest for r in self.sources]

    def cal_label(self):
        return f'标定 #{self.cal_id}' if self.cal_id else '第五章名义系数'

    def track_key(self):
        return self.group.currentData(),self.temp_key()

    def temp_key(self):
        return tuple((r.path.name,r.digest) for r in self.sources)

    def edit_temperatures(self):
        self.stop()
        if TemperatureEditor(self).exec():
            self.session_temps[self.temp_key()]=self.temps
            self.render()

    def delta(self,i):
        if self.ref is None:
            return None
        if self.algorithm.currentIndex()==1:
            return 0.0 if i==self.ref else self.dt.value()
        if self.algorithm.currentIndex()==3:
            return offset(self.temps,self.seq[i][0],self.seq[self.ref][0])
        return None

    def metadata(self,i):
        if self.sim:
            return ('','','','','')
        group=self.group.currentData()
        r=self.sources[i]
        return self.register.get((group,r.path.name,r.digest))

    def inapplicable(self,i):
        return self.metadata(i)[3]=='不适用' or (self.ref is not None and self.metadata(self.ref)[3]=='不适用')

    def estimate(self,i,details=None):
        f = self.seq[i]
        if self.sim:
            return None,'模型输入 · 非测量结果'
        if self.tracks and not self.tracks.mapping:
            return None,'全谱跟踪 · 未映射四谷'
        if f[4]!='两法一致':
            return None,'当前帧未通过双方法一致性检查' if self.profile.currentIndex() else '未匹配定位参数，仅浏览原谱'
        if self.algorithm.currentIndex()==0:
            return None,'选择解算方法并设置参考帧'
        if self.ref is None:
            return None,'请选取两法一致的参考帧'
        if self.algorithm.currentIndex()==2 and len(f[3])!=4:
            return None,'四谷反演需要完整的 MI 四谷'
        if self.inapplicable(i):
            return None,'台账标定不适用 · 请复核当前或参考帧'
        dt = self.delta(i)
        if self.algorithm.currentIndex()==3 and dt is None:
            return None,'参考帧温度缺失' if self.seq[self.ref][0] not in self.temps else '本帧温度缺失'
        result = solve(f[3],self.seq[self.ref][3],dt,self.k)
        # A pair of in-range endpoints cannot span more than the whole 1-D test interval.
        mi = len(f[3])==4
        diag=None
        if mi:
            k=COEFF[:4] if self.k is None else self.k
            v=(f[3]-self.seq[self.ref][3])*1000-k@[result.rh,result.temp]
            diag=assess(v,self.journal.prefs)
            if details is not None:
                details.append(diag)
        if abs(result.temp)>(50 if mi else 45)+1e-8 or (mi and abs(result.rh)>50+1e-8):
            return None,'超出单项试验跨度，已停止本帧输出'
        if diag and diag.reason:
            return None,diag.reason
        return result,self.cal_label()+'试算 · 非实测'

    def stop(self):
        self.timer.stop()
        self.play.setText('播放')

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        else:
            if self.files.currentRow()==len(self.seq)-1:
                self.files.setCurrentRow(0)
            self.play.setText('暂停')
            self.timer.start()

    def manual(self,delta):
        self.stop()
        self.step(delta)

    def step(self,delta):
        self.seek.setValue(self.seek.value()+delta)
        if self.seek.value()==self.seek.maximum():
            self.stop()

    def render(self,*_):
        i = self.files.currentRow()
        if i<0 or not hasattr(self,'accent') or i>=len(self.seq):
            return
        self.seek.setValue(i)
        f = self.seq[i]
        name,x,channels,z,state = f[:5]
        j = self.channel.currentIndex()
        if j>=len(channels):
            return
        self.counter.setText(f'{i+1} / {len(self.seq)}')
        self.info.setToolTip(f'{name} · {len(x)} 点')
        self.info.setText((f'#{self.indices[i]+1} ' if self.subset else '')+f'{name[:16]} · {len(x)} 点')
        self.caption.setText(('模拟采集    /    ' if self.sim else '本地原谱    /    ')+['归一化光谱 C','输出光谱 A','参考光谱 B'][j])
        p = self.chart
        p.clear()
        p.setLabel('bottom','波长  (nm)')
        p.setLabel('left','dBm' if j else 'dB')
        p.plot(x,channels[j],pen=pg.mkPen(self.accent,width=1.6))
        if not j:
            for k,v in self.peaks(i).items():
                y = self.inspector.marker(i,k,v)
                color=self.trends.color(k)
                if self.tracks and not self.trends.checks[k].isChecked():
                    color='#8e9caf'
                p.plot([v],[y],pen=None,symbol='o',symbolBrush=color,symbolPen=None,symbolSize=8)
                tag = pg.TextItem(('P' if self.tracks else 'D')+str(k+1),color=color,anchor=(0.5,0))
                p.addItem(tag)
                tag.setPos(v,y)
        p.setXRange(x.min(),x.max(),padding=.01)
        p.setYRange(min(channels[j]),max(channels[j]),padding=.14)
        self.inspector.draw(i,j)
        self.state.setText('波谷定位    /    '+str(len(z))+' 谷')
        self.quality.setText(state)
        good=state in ('两法一致','模型设定','仅回放','全谱跟踪')
        self.quality.setStyleSheet('border-radius:5px;padding:6px 8px;font-weight:bold;'+
            ('background:#d8f4ec;color:#076452' if good else 'background:#ffedcc;color:#934713'))
        prefix='模拟' if self.sim else '试算'
        self.metric_titles[0].setText(prefix+'   ΔRH')
        self.metric_titles[1].setText(('外部' if not self.sim and self.algorithm.currentIndex() in (1,3) else prefix)+'   ΔT')
        reference=self.seq[self.ref][3] if self.ref is not None else None
        table_rows=[]
        for n,v in enumerate(z):
            shift=f'{v-reference[n]:+.3f}' if reference is not None and len(reference)==len(z) else '—'
            table_rows.append(f'<tr><td>D{n+1}</td><td align="right">{v:.3f}</td><td align="right">{shift}</td></tr>')
        self.values.setText('<table width="100%" cellspacing="5"><tr><td>谷</td><td align="right">λ / nm</td><td align="right">Δλ / nm</td></tr>'+''.join(table_rows)+'</table>' if len(z) else '当前帧无可用谷位')
        if self.tracks:
            frame=self.tracks.frames[i]
            self.state.setText(f'全谱 · {len(frame)} 谷')
            self.quality.setText(state if state!='全谱跟踪' else f'候选 {len(frame)} · 一致 {sum(d.status=="两法一致" for d in frame.values())}')
            self.quality.setToolTip(self.mapping_label())
            summary=[f'P{k+1}　{d.nm:.3f} nm　{d.status}' for k,d in frame.items()]
            self.values.setToolTip('\n'.join(summary))
            short=[f'P{k+1}　{d.nm:.3f} nm' for k,d in frame.items()]
            limit=5 if getattr(self,'dense',True) else 9
            if len(short)>limit:
                short=short[:limit-1]+[f'另 {len(short)-limit+1} 谷 · 点击选谷与参数']
            self.values.setText('\n'.join(short) or '本帧无可用候选谷')
        else:
            self.quality.setToolTip('')
            self.values.setToolTip('')
        self.reference.setEnabled(state=='两法一致')
        self.reference.setText('设为参考' if self.ref is None else '参考 '+self.seq[self.ref][0][:14]+' · 重设')
        self.cal_button.setEnabled(not self.tracks or bool(self.tracks.mapping))
        self.cal_button.setText('参数标定  ·  '+(f'#{self.cal_id}' if self.cal_id else '名义系数'))
        self.temp_button.setText(f'温度表 {len(self.temps)}/{len(self.seq)}')
        details=[]
        result,reason = self.estimate(i,details)
        self.note.setStyleSheet('font-weight:bold;color:#dc8228' if not result and not self.sim else '')
        self.note.setText(reason)
        if self.tracks and not self.tracks.mapping:
            self.cal_button.setText('选谷与参数中映射四谷')
        self.residual.setStyleSheet('padding:6px;border-radius:5px;background:'+('#253750' if self.dark else '#edf3fb'))
        self.residual.setText('模型输入 · 无反演残差' if self.sim else '反演残差 RMS     —')
        if result:
            source = '外部温差' if self.algorithm.currentIndex() in (1,3) else '反演温差'
            self.residual.setText(f'回代残差 RMS   {result.rms:.2f} pm' if len(z)>1 else '单谷补偿 · 无独立残差')
            self.note.setText(f'{reason}\n{source} · 未补偿 {result.raw:+.2f} %RH')
        values = f[5:] if self.sim else (result.rh,result.temp) if result else (None,None)
        d=details[0] if details else None
        prefs=self.journal.prefs
        if d:
            self.residual.setText(f'RMS   {d.rms:.2f} pm\n最大偏差 D{d.largest+1}   {d.peak:.2f} pm')
            self.residual.setToolTip('各谷回代残差（pm）\n'+'  /  '.join(f'D{n+1} {v:+.2f}' for n,v in enumerate(d.residuals))+'\n最大偏差只供复查，不能单独认定故障。')
            rows=''.join(f'<tr><td>D{j+1}</td><td align="right">{v:.3f}</td><td align="right">{v-reference[j]:+.3f}</td><td align="right">{d.residuals[j]:+.1f}</td></tr>' for j,v in enumerate(z))
            self.values.setText('<table width="100%" cellspacing="2" style="font-size:12px"><tr><td>谷</td><td align="right">λ nm</td><td align="right">Δλ nm</td><td align="right">残差 pm</td></tr>'+rows+'</table>')
            if not result:
                self.quality.setText('定位一致 · 输出拦截')
                self.quality.setStyleSheet('background:#ffedcc;color:#934713;padding:6px;')
            elif not (prefs['gate_rms'] or prefs['gate_peak']):
                self.quality.setText('定位一致 · 未设残差限值')
        else:
            self.residual.setToolTip('')
        messages=issues(state,reason,values,d.rms if d else None,prefs)
        self.badge.setText('⚠  '+str(len(messages))+' 项报警' if messages else '报警记录')
        self.badge.setStyleSheet('background:#ae3c20;color:white' if messages else '')
        self.badge.setToolTip('；'.join(messages))
        try:
            self.journal.record(self.scope(),name,messages)
        except sqlite3.Error as exc:
            self.badge.setText('记录失败')
            self.badge.setToolTip(str(exc))
        for k,u in enumerate([' %RH',' °C']):
            self.metrics[k].setText((f'{values[k]:+.2f}' if values[k] is not None else '—')+u)
        self.trends.draw(i)

    def export(self):
        self.stop()
        path,_ = QFileDialog.getSaveFileName(self,'导出当前序列','模拟设定.csv' if self.sim else '谷位记录.csv','CSV (*.csv)')
        if path:
            try:
                self.save(path)
            except FileExistsError:
                QMessageBox.warning(self,'文件已存在','为保护原谱，请另选新文件名。')
            except OSError as err:
                QMessageBox.warning(self,'导出失败',str(err))

    def snapshot(self):
        stamp=datetime.now().astimezone().isoformat(timespec='seconds')
        rows=[['来源','编号','状态','D1_nm','D2_nm','D3_nm','D4_nm','模拟ΔRH_%RH','模拟ΔT_°C','版本','SHA256',
               '定位配置','方法','参考文件','设置ΔT_°C','试算ΔRH_%RH','试算ΔT_°C','残差RMS_pm','未补偿_%RH','说明',
               '外部温度_°C','标定','系数矩阵_json','整批温差_°C','快照时间','模拟配置_json','模拟时间_s','RMS拦截_pm','单谷拦截_pm','最大残差谷','D1残差_pm','D2残差_pm','D3残差_pm','D4残差_pm','样品','工况','实验日期','标定适用性','依据']]
        src='模拟' if self.sim else self.group.currentData()
        k=self.k if self.k is not None else (COEFF[4:] if self.profile.currentText()=='LPFG S3' else COEFF[:4])
        for i,f in enumerate(self.seq):
            details=[]
            r,reason=self.estimate(i,details)
            d=details[0] if details else None
            digest='' if self.sim else self.sources[i].digest
            ref=self.seq[self.ref][0] if self.ref is not None else ''
            dt=self.delta(i)
            rows.append([src,f[0],f[4],*f[3],*(['']*(4-len(f[3]))),*(f[5:] or ['','']),VERSION,digest,
                         '' if self.sim else self.profile.currentText(),'模拟' if self.sim else self.algorithm.currentText(),
                         ref,'' if dt is None else dt,*([r.rh,r.temp,r.rms,r.raw] if r else ['','',d.rms if d else '','']),reason,
                         self.temps.get(f[0],''),self.cal_label(),dump(k.tolist()) if self.sim or self.profile.currentIndex() else '',
                         self.dt.value() if self.algorithm.currentIndex()==1 else '',stamp,dump(self.sim_config) if self.sim else '',
                         i*self.sim_config['period']/1000 if self.sim else '',
                         self.journal.prefs['gate_rms'],self.journal.prefs['gate_peak'],
                         'D'+str(d.largest+1) if d else '',*(d.residuals if d else ['']*4),*self.metadata(i)])
        if self.tracks:
            rows[0].extend(['全谱配置_json','全谱轨迹_json','四谷映射'])
            for j,row in enumerate(rows[1:]):
                row.extend([dump(self.tracks.settings()),dump(self.tracks.detail(j)),self.mapping_label()])
                if not self.tracks.mapping:
                    row[21]='未映射'
                    row[22]=''
        if self.subset:
            rows[0].append('原批次序号')
            for row,n in zip(rows[1:],self.indices):
                row.append(n+1)
        return rows

    def save(self,path):
        export_rows(path,self.snapshot())

    def archive(self):
        self.stop()
        label='模拟采集' if self.sim else self.algorithm.currentText()+' / '+self.cal_label()
        try:
            idx=self.store.add('run',self.scope(),label,self.snapshot())
            self.status.setText(f'已存档 #{idx}   ·   {len(self.seq)} 帧   ·   在「历史数据」查看或导出')
        except (sqlite3.Error,ValueError) as exc:
            QMessageBox.warning(self,'存档失败',str(exc))

    def restore(self,rows):
        frames=[dict(zip(rows[0],row)) for row in rows[1:]]
        first=frames[0]
        if first['方法']=='模拟':
            from spectra import DEFAULT_SIM
            self.sim_config=json.loads(first['模拟配置_json']) if first.get('模拟配置_json') else DEFAULT_SIM.copy()
            self.model=simulate(self.sim_config)
            self.mode(True)
            self.reload()
            self.files.setCurrentRow(0)
            return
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
        method=self.algorithm.findText(first['方法'])
        profile=self.profile.findText(first['定位配置'])
        if min(method,profile)<0:
            raise ValueError('当前版本不支持此方法或模板')
        cal=first['标定']
        cid=int(cal.split('#')[1]) if '#' in cal else 0
        matrix=None
        if cid:
            data=self.store.get(cid)
            if dump(data['k'])!=first['系数矩阵_json'] or data['hashes']!=[h for _,h in ids]:
                raise ValueError('标定快照不匹配')
            matrix=np.array(data['k'])
        self.mode(False)
        self.group.setCurrentIndex(self.group.findData(src))
        self.indices,self.sources=indices,selected
        if first['定位配置']==AUTO:
            saved=Tracks(selected,json.loads(first['全谱配置_json']))
            self.track_settings[self.track_key()]=saved.settings()
        self.profile.setCurrentIndex(profile)
        self.reprocess()
        self.cal_id,self.k=cid,matrix
        self.temps={r['编号']:r['外部温度_°C'] for r in frames if r['外部温度_°C']!=''}
        self.session_temps[self.temp_key()]=self.temps
        self.ref=next((i for i,r in enumerate(frames) if r['编号']==first['参考文件'] and self.seq[i][4]=='两法一致'),None)
        self.algorithm.setCurrentIndex(method)
        if method==1:
            self.dt.setValue(first['整批温差_°C'])
        self.nav.setCurrentRow(1)
        self.files.setCurrentRow(self.ref or 0)
        self.render()
        self.status.setText('已载入复算 · 使用当前阈值及台账，原始历史快照保持不变')

    def jump(self,url):
        self.mode(False)
        self.group.setCurrentIndex(int(url.path()))
        self.nav.setCurrentRow(1)

    def page(self,i):
        self.stop()
        self.stack.setCurrentIndex(0 if i<3 else i-2)
        if i==9:
            self.catalog.refresh()
            return
        if i==8:
            self.compare.refresh()
            return
        self.inspector.setVisible(i==2)
        if i==6:
            self.settings.load(self.journal.prefs)
            return
        if i==7:
            self.alarms.refresh()
            return
        if i<3:
            self.drawer.setVisible(i==1)
            if i==1 and self.sim and self.data:
                self.mode(False)
                self.nav.setCurrentRow(1)
            if i==2:
                self.channel.setCurrentIndex(0)
            self.trend.parentWidget().setVisible(i!=2)
            self.render()
            return
        if i==3:
            self.calibration.refresh()
            return
        elif i==4:
            content = '批次索引 · 点击目录进入回放'
            for idx,(group,seq) in enumerate(self.data.items()):
                content += f'<p><a href="batch:{idx}">{escape(group)}</a>　{len(seq)} 份</p>'
            content += '<hr>已跳过'+''.join(f'<p>{escape(str(p.name))}　{escape(reason)}</p>' for p,reason in self.rejected)
            self.details.setHtml(content)
            self.history.refresh()
            return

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
