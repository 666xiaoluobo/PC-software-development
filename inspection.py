"""Overlay and inspect the exact five-point search / eleven-point fit."""
from html import escape
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QComboBox,QLabel,QWidget,QHBoxLayout,QFileDialog
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QPushButton,QMenu,QSizePolicy
import track_ui
import frames
from editors import action,warning
from figures import COLORS,write_chart


class Inspector(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w
        self.focus=QComboBox()
        self.focus.addItems(['全谱','D1','D2','D3','D4'])
        self.focus.currentIndexChanged.connect(w.render)
        self.zoom=QComboBox()
        self.zoom.addItems(['跟踪窗口','拟合细节'])
        self.zoom.currentIndexChanged.connect(w.render)
        self.pins=[]
        self.status=QLabel()
        row=QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        self.view=QComboBox()
        self.view.addItems(['当前原谱','原谱对照','整批原谱','整批滤波'])
        self.view.currentIndexChanged.connect(w.render)
        self.choose=action('选帧',lambda:frames.choose(w))
        self.choose.setToolTip('按原批次序号勾选或输入范围，应用到分析及导出')
        self.processing=action('预处理',lambda:track_ui.edit(w,filters=True))
        self.processing.setToolTip('预览滤波方式，拖动或输入搜索波段')
        pin=QPushButton('固定')
        menu=QMenu(pin)
        menu.addAction('固定当前原谱（最多 3 帧）',self.pin)
        menu.addAction('清除固定',self.clear)
        pin.setMenu(menu)
        self.pin_button=pin
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        for obj in (self.view,self.choose,self.processing,self.focus,self.zoom,pin,self.status):
            row.addWidget(obj)
        row.setStretch(6,1)

    def reset(self):
        self.view.blockSignals(True)
        self.view.setCurrentIndex(0)
        self.view.blockSignals(False)
        self.pins.clear()
        self.focus.blockSignals(True)
        self.focus.setCurrentIndex(0)
        self.focus.blockSignals(False)

    def pin(self):
        self.view.setCurrentIndex(0)
        i=self.w.files.currentRow()
        if i not in self.pins:
            self.pins=(self.pins+[i])[-3:]
        self.w.render()

    def clear(self):
        self.pins.clear()
        self.w.render()

    def marker(self,i,k,v):
        w=self.w
        _,x,traces=w.seq[i][:3]
        if w.tracks:
            return w.tracks.frames[i][k].db
        idx=w.windows[i][k][2]
        cut=slice(idx-5,idx+6)
        return np.polyval(np.polyfit(x[cut]-x[idx],traces[0][cut],2),v-x[idx])

    def draw(self,i,j):
        w=self.w
        p=w.chart
        name,x,channels,z=w.seq[i][:4]
        y=channels[j]
        self.lines=[(name,x,y,COLORS[0],False)]
        peaks=w.peaks(i)
        prefix='P' if w.tracks else 'D'
        self.marks=[] if j else [(prefix+str(k+1),v,self.marker(i,k,v)) for k,v in peaks.items()]
        self.focus.setEnabled(not j)
        if w.nav.currentRow()!=0:
            return
        enabled=w.tracks is not None and not j
        self.processing.setEnabled(enabled)
        for option in (1,3):
            self.view.model().item(option).setEnabled(enabled)
        mode=self.view.currentIndex()
        if not enabled and mode in (1,3):
            self.view.blockSignals(True)
            self.view.setCurrentIndex(0)
            self.view.blockSignals(False)
            mode=0
        self.zoom.setVisible(mode<2 and not j and self.focus.currentIndex()>0)
        self.focus.setVisible(mode<2 and not j)
        self.pin_button.setVisible(mode==0)
        self.processing.setVisible(enabled)
        self.status.setText('')
        self.status.setToolTip('')
        if enabled and w.tracks.process['band']:
            lo,hi=w.tracks.process['band']
            for edge in (lo,hi):
                p.addLine(x=edge,pen=pg.mkPen('#159783',style=Qt.DashLine))
        if mode>=2:
            p.clear()
            self.lines=[]
            self.marks=[]
            self.focus.setEnabled(False)
            self.zoom.setEnabled(False)
            for n,f in enumerate(w.seq):
                curve=f[2][j] if mode==2 else w.tracks.filtered[n]
                if curve is None:
                    continue
                color=QColor.fromHsv(int(225-205*n/max(len(w.seq)-1,1)),195,235 if w.dark else 186).name()
                item=p.plot(f[1],curve,pen=pg.mkPen(color,width=2.6 if n==i else 1.2))
                item.setZValue(1 if n==i else 0)
                self.lines.append((f'#{w.indices[n]+1}',f[1],curve,color,False))
            p.autoRange(padding=.05)
            extra=' · '+w.tracks.label if mode==3 else ''
            w.caption.setText(f'{self.view.currentText()} · {len(self.lines)}/{len(w.seq)} 帧'+extra)
            w.caption.setToolTip('蓝 → 橙，按文件顺序，当前帧加粗。异常网格不显示滤波曲线。')
            self.status.setText('蓝 → 橙')
            return
        if mode==1:
            curve=w.tracks.filtered[i]
            self.lines[0]=(w.signal_name()+' 原谱',x,y,COLORS[0],False)
            if curve is not None:
                p.plot(x,curve,pen=pg.mkPen('#ec852e',width=2))
                self.lines.append((w.tracks.label,x,curve,'#d27519',False))
                self.status.setText(w.tracks.label)
                self.status.setToolTip(w.tracks.label)
            else:
                self.status.setText('网格异常')
                self.status.setToolTip('波长网格异常 · 仅显示原谱')
        else:
            for n in self.pins:
                if n==i:
                    continue
                f=w.seq[n]
                color=COLORS[len(self.lines)+1]
                p.plot(f[1],f[2][j],pen=pg.mkPen(color,width=1.6))
                self.lines.append((f[0],f[1],f[2][j],color,False))
            self.status.setText(f'固定 {len(self.pins)}/3')
            self.status.setToolTip(' · '.join(w.seq[n][0] for n in self.pins))
        k=self.focus.currentIndex()-1 if not j else -1
        self.zoom.setEnabled(k in peaks)
        if k not in peaks:
            if k>=0:
                self.status.setText('特征未定位')
            ax=np.concatenate([r[1] for r in self.lines])
            ay=np.concatenate([r[2] for r in self.lines])
            p.setXRange(min(ax),max(ax),padding=.01)
            p.setYRange(min(ay),max(ay),padding=.14)
        else:
            if w.tracks:
                dip=w.tracks.frames[i][k]
                seed,half,idx=dip.nm,dip.half,dip.index
                if dip.status.startswith('粗定位'):
                    self.status.setText(dip.status)
                    p.setXRange(seed-half,seed+half,padding=.03)
                    self.marks=[self.marks[list(peaks).index(k)]]
                    return
            else:
                seed,half,idx=w.windows[i][k]
            cut=slice(idx-5,idx+6)
            measured=w.tracks.filtered[i] if w.tracks and w.tracks.use_filtered else y
            xs,ys=x[cut],measured[cut]
            poly=np.polyfit(xs-x[idx],ys,2)
            smooth=np.linspace(xs[0],xs[-1],121)
            fitted=np.polyval(poly,smooth-x[idx])
            rms=np.sqrt(np.mean((np.polyval(poly,xs-x[idx])-ys)**2))
            p.plot(xs,ys,pen=None,symbol='o',symbolSize=6,symbolBrush=w.accent)
            p.plot(smooth,fitted,pen=pg.mkPen(COLORS[3],width=2.5))
            self.lines.append(('二次拟合',smooth,fitted,COLORS[3],False))
            if measured is y:
                self.lines[0]=(name,x,y,COLORS[0],(xs[0],xs[-1]))
            else:
                self.lines.append(('处理谱采样',xs,ys,'#d27519',True))
            self.status.setText(f'RMS {rms:.4f} dB')
            self.status.setToolTip(f'窗口 {seed-half:.3f} 至 {seed+half:.3f} nm · 11 点二次拟合')
            for boundary in [seed-half,seed+half]:
                p.addLine(x=boundary,pen=pg.mkPen('#899bb3',style=Qt.DashLine))
            # Cover the full tracking window. Mouse wheel can zoom into sample points.
            if self.zoom.currentIndex():
                seed,half=x[idx],(xs[-1]-xs[0])*.72
            p.setXRange(seed-half,seed+half,padding=.03)
            visible=[b[(a>=seed-half)&(a<=seed+half)] for _,a,b,_,_ in self.lines]
            vals=np.concatenate(visible)
            p.setYRange(min(vals),max(vals),padding=.2)
            self.marks=[self.marks[list(peaks).index(k)]]
        legend='   '.join(f'<span style="color:{color if pos else w.accent}">━ {escape(label[:12])}</span>'
                          for pos,(label,_,_,color,_) in enumerate(self.lines))
        w.caption.setToolTip('  /  '.join(f'{i+1}  {r[0]}' for i,r in enumerate(self.lines)))
        w.caption.setText('实验'+' · '+w.signal_name()+'    '+legend)

    def save(self,path,trend=False):
        w=self.w
        i=w.files.currentRow()
        j=0
        if trend:
            p=w.trend
            lines=w.trends.lines
            title=w.trends.title
            args=(title,p.getAxis('bottom').labelText,p.getAxis('left').labelText,p.viewRange(),lines,[])
        else:
            label='实验光谱'+'  /  Trace '+w.signal_name()
            if w.nav.currentRow()==0:
                label+=' · '+self.view.currentText()
                if self.view.currentIndex()>=2:
                    label+=f' · {len(self.lines)} 帧（# 为批内序号）'
                if w.tracks and self.view.currentIndex() in (1,3):
                    label+=' · '+w.tracks.label
            if w.nav.currentRow()==0 and self.view.currentIndex()<2 and self.focus.currentIndex() and not j and self.focus.currentIndex()-1 in w.peaks(i):
                label+='  /  '+self.focus.currentText()
            args=(label,'波长 (nm)','信号 ('+w.signal_unit()+')',w.chart.viewRange(),self.lines,self.marks)
        if not any(np.isfinite(r[2]).any() for r in args[-2]):
            raise ValueError('暂无有效曲线')
        write_chart(path,w.journal.prefs['dpi'],*args)

    def export(self,trend=False):
        path,fmt=QFileDialog.getSaveFileName(self,'保存科研图表','trend' if trend else 'spectrum','PNG (*.png);;PDF (*.pdf)')
        if path:
            if not path.lower().endswith(('.png','.pdf')):
                path+='.pdf' if fmt.startswith('PDF') else '.png'
            try:
                self.save(path,trend)
                self.w.status.setText('图表已保存 · '+path)
            except (ValueError,OSError) as exc:
                warning(self,exc)
