"""Preview and edit filtering and search limits before committing a batch."""
import pyqtgraph as pg
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QLabel,
                               QSpinBox,QDoubleSpinBox,QCheckBox,QPushButton)
from preprocessing import METHODS,validate,filtered


class FilterPanel(QWidget):
    def __init__(self,tracks,i,window):
        super().__init__()
        self.source=tracks.sources[i]
        self.points=window
        self.limits=(min(s.x.min() for s in tracks.sources),max(s.x.max() for s in tracks.sources))
        layout=QVBoxLayout(self)
        top=QHBoxLayout()
        layout.addLayout(top)
        self.method=QComboBox()
        self.method.addItems(METHODS)
        self.method.setCurrentIndex(tracks.process['method'])
        self.bins=QSpinBox()
        self.bins.setRange(1,10000)
        self.bins.setValue(tracks.process['bins'])
        self.bins.setPrefix('截止频点 k ≤ ')
        self.points.setPrefix('窗口 ')
        self.points.setSuffix(' 点')
        self.points.setSingleStep(2)
        self.points.setMinimum(1)
        top.addWidget(self.method)
        top.addWidget(self.points)
        top.addWidget(self.bins)
        top.addStretch()
        reset=QPushButton('恢复默认')
        top.addWidget(reset)
        self.plot=pg.PlotWidget(background='#102d50')
        self.plot.setMinimumHeight(105)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.plot.setMouseEnabled(x=False,y=False)
        self.plot.showGrid(x=True,y=True,alpha=.16)
        layout.addWidget(self.plot,1)
        x=self.source.x
        self.plot.plot(x,self.source.traces[0],pen=pg.mkPen('#aec3db',width=1.3))
        self.curve=self.plot.plot(pen=pg.mkPen('#ffb858',width=2))
        self.region=pg.LinearRegionItem(bounds=self.limits,brush=(76,184,241,45),
                                        pen=pg.mkPen('#5ddac9',width=2))
        self.plot.addItem(self.region)
        self.plot.setXRange(*self.limits,padding=.015)
        line=QHBoxLayout()
        layout.addLayout(line)
        self.enabled=QCheckBox('限定波段')
        line.addWidget(self.enabled)
        self.bounds=[]
        for idx,value in enumerate(tracks.process['band'] or self.limits):
            spin=QDoubleSpinBox()
            spin.setDecimals(4)
            spin.setRange(0.0001,10000)
            spin.setSuffix(' nm')
            spin.setValue(value)
            spin.setKeyboardTracking(False)
            line.addWidget(spin)
            self.bounds.append(spin)
        self.measure=QCheckBox('用处理谱读数')
        self.measure.setChecked(tracks.use_filtered)
        line.addWidget(self.measure)
        line.addStretch()
        self.note=QLabel()
        layout.addWidget(self.note)
        self.enabled.setChecked(bool(tracks.process['band']))
        self.enabled.toggled.connect(self.changed)
        for field in self.bounds:
            field.valueChanged.connect(self.changed)
        self.region.sigRegionChanged.connect(self.drag)
        self.region.sigRegionChangeFinished.connect(self.preview)
        self.method.currentIndexChanged.connect(self.preview)
        self.bins.valueChanged.connect(self.preview)
        self.points.valueChanged.connect(self.preview)
        reset.clicked.connect(self.reset)
        self.changed()

    def reset(self):
        self.method.setCurrentIndex(1)
        self.points.setValue(11)
        self.bins.setValue(60)
        self.measure.setChecked(False)
        self.enabled.setChecked(False)
        for spin,val in zip(self.bounds,self.limits):
            spin.setValue(val)

    def drag(self):
        for spin,x in zip(self.bounds,self.region.getRegion()):
            spin.blockSignals(True)
            spin.setValue(x)
            spin.blockSignals(False)

    def changed(self,*_):
        active=self.enabled.isChecked()
        self.region.setVisible(active)
        for field in self.bounds:
            field.setEnabled(active)
        if active:
            self.region.blockSignals(True)
            self.region.setRegion([s.value() for s in self.bounds])
            self.region.blockSignals(False)

        self.preview()

    def config(self):
        band=[s.value() for s in self.bounds] if self.enabled.isChecked() else None
        if band and (band[0]<self.limits[0]-.0001 or band[1]>self.limits[1]+.0001):
            raise ValueError('搜索范围超出本批光谱')
        return validate(dict(method=self.method.currentIndex(),bins=self.bins.value(),band=band),
                        self.points.value())

    def preview(self,*_):
        m=self.method.currentIndex()
        self.points.setVisible(m in (1,3,4))
        self.bins.setVisible(m==2)
        r=self.source
        self.curve.clear()
        if r.error:
            self.note.setText(r.error+' · 该帧仅显示原谱')
            return
        try:
            if m in (1,3,4) and not self.points.value()%2:
                raise ValueError('窗口须为奇数')
            y=filtered(r.x,r.traces[0],self.points.value(),self.config())
            self.curve.setData(r.x,y)
            self.note.setText('灰蓝为原谱，橙色为处理结果。勾选限定波段后拖动边界，应用至整批。')
        except ValueError as exc:
            self.note.setText(str(exc))
