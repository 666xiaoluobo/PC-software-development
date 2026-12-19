"""Self-contained demonstration. No writes to the user's session or alarm log."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QDialog,QLabel,QVBoxLayout,QHBoxLayout,QFrame
import pyqtgraph as pg
import numpy as np
from editors import line,action
from spectra import simulate
from tracking import Tracks


class Demo(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('光纤温湿度监测系统 · 演示')
        self.setStyleSheet("""
            QDialog {background:#0b1829;}
            QLabel {color:#e7f1fe;background:transparent;}
            QPushButton {background:#1b3351;color:#f3f7fe;border-radius:7px;padding:10px 18px;}
            QPushButton:hover {background:#235da8;}
            #panel {background:#122740;border-radius:12px;}
            #number {font-size:28px;font-weight:bold;color:#65e7ce;}
            #stage {font-size:24px;font-weight:bold;}
        """)
        self.scenes=[]
        self.tracks=None
        if w.data:
            group=w.group.currentData()
            items=w.data[group]
            self.tracks=Tracks(items) if w.sim else w.tracks
            self.scenes.append(('实验回放',group,w.seq if not w.sim else self.tracks.sequence(),950))
        self.scenes.extend([
            ('模拟采集','正弦变化 · 模型输入，非测量结果',simulate(dict(noise=.03)),150),
            ('异常演示','模拟 D3 失谷 · 中段隐藏谷位，恢复后继续',simulate(dict(fault='D3 失谷',wave='阶跃',frames=31)),260)])
        self.stage=self.frame=0
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.finished.connect(self.timer.stop)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(34,26,34,24)
        outer.setSpacing(15)
        self.title=QLabel()
        self.title.setObjectName('stage')
        self.count=QLabel()
        line(outer,self.title,None,self.count,action('退出  Esc',self.reject))
        self.source=QLabel()
        self.source.setWordWrap(True)
        self.source.setTextFormat(Qt.PlainText)
        outer.addWidget(self.source)
        row=QHBoxLayout()
        outer.addLayout(row)
        self.cards=[]
        for _ in range(3):
            pane=QFrame()
            pane.setObjectName('panel')
            row.addWidget(pane,1)
            col=QVBoxLayout(pane)
            col.setContentsMargins(18,12,18,14)
            name,value=QLabel(),QLabel()
            value.setObjectName('number')
            col.addWidget(name)
            col.addWidget(value)
            self.cards.append((name,value))
        self.plot=pg.PlotWidget(background='#10233b')
        self.plot.setLabel('left','归一化光谱  (dB)')
        self.plot.setLabel('bottom','波长  (nm)')
        for axis in ['left','bottom']:
            self.plot.getAxis(axis).setTextPen('#dde9fa')
        self.plot.showGrid(x=True,y=True,alpha=.17)
        outer.addWidget(self.plot,1)
        self.note=QLabel()
        self.play=action('暂停',self.toggle)
        line(outer,self.note,None,action('上一段',lambda:self.jump(-1)),self.play,action('下一段',lambda:self.jump(1)))
        self.draw()

    def showEvent(self,event):
        super().showEvent(event)
        self.timer.start()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Space:
            self.toggle()
        elif event.key() in (Qt.Key_Right,Qt.Key_Left):
            self.jump(1 if event.key()==Qt.Key_Right else -1)
        else:
            super().keyPressEvent(event)

    def jump(self,delta):
        self.stage=(self.stage+delta)%len(self.scenes)
        self.frame=0
        self.draw()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText('继续')
        else:
            self.timer.start()
            self.play.setText('暂停')

    def advance(self):
        if self.frame+1>=len(self.scenes[self.stage][2]):
            self.jump(1)
        else:
            self.frame+=1
            self.draw()

    def draw(self):
        label,source,seq,ms=self.scenes[self.stage]
        f=seq[self.frame]
        name,x,channels,z,state=f[:5]
        fault=state=='D3 失谷'
        self.timer.setInterval(900 if fault else ms)
        self.title.setText(f'光纤温湿度监测    /    {label}')
        self.source.setText(source)
        self.count.setText(f'场景 {self.stage+1} / {len(self.scenes)}     帧 {self.frame+1} / {len(seq)}')
        if len(f)==5 and self.tracks:
            frame=self.tracks.frames[self.frame]
            z=np.array([d.nm for d in frame.values()])
            values=[('采样点数',str(len(x))),('候选谷数',str(len(frame)))]
        elif len(f)==5:
            values=[('采样点数',str(len(x))),('D1 波长',f'{z[0]:.3f} nm' if len(z) else '—')]
        else:
            values=[('设定 ΔRH',f'{f[5]:+.2f} %RH'),('设定 ΔT',f'{f[6]:+.2f} °C')]
        values.append(('当前状态',state))
        for (a,b),(k,v) in zip(self.cards,values):
            a.setText(k)
            b.setText(v)
            b.setStyleSheet('color:#ffaf68' if fault else '')
        p=self.plot
        p.clear()
        p.plot(x,channels[0],pen=pg.mkPen('#51decf',width=2))
        if len(z):
            p.plot(z,np.interp(z,x,channels[0]),pen=None,symbol='o',symbolBrush='#ffad50',symbolSize=10)
        p.setXRange(x[0],x[-1],padding=.01)
        p.setYRange(min(channels[0]),max(channels[0]),padding=.12)
        self.note.setText(f'{name}     ·     自动循环    /    空格暂停    /    ← → 切换场景')
