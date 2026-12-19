"""Overlay and inspect the exact five-point search / eleven-point fit."""
from html import escape
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QComboBox,QLabel,QWidget,QHBoxLayout,QFileDialog
from PySide6.QtCore import Qt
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
        for obj in (self.focus,self.zoom,action('叠加当前帧',self.pin),action('清除叠加',self.clear),self.status):
            row.addWidget(obj)
        row.addStretch()

    def reset(self):
        self.pins.clear()
        self.focus.blockSignals(True)
        self.focus.setCurrentIndex(0)
        self.focus.blockSignals(False)

    def pin(self):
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
        if w.sim:
            return np.interp(v,x,traces[0])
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
        if w.nav.currentRow()!=2:
            return
        for n in self.pins:
            if n==i:
                continue
            f=w.seq[n]
            color=COLORS[len(self.lines)+1]
            p.plot(f[1],f[2][j],pen=pg.mkPen(color,width=1.6))
            self.lines.append((f[0],f[1],f[2][j],color,False))
        k=self.focus.currentIndex()-1 if not j else -1
        self.zoom.setEnabled(k in peaks)
        self.status.setText(f'已固定 {len(self.pins)} / 3')
        self.status.setToolTip(' · '.join(w.seq[n][0] for n in self.pins))
        if k not in peaks:
            if k>=0:
                self.status.setText('该谷未定位')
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
            elif w.sim:
                seed,half,idx=z[k],5,np.argmin(abs(x-z[k]))
            else:
                seed,half,idx=w.windows[i][k]
            cut=slice(idx-5,idx+6)
            xs,ys=x[cut],y[cut]
            poly=np.polyfit(xs-x[idx],ys,2)
            smooth=np.linspace(xs[0],xs[-1],121)
            fitted=np.polyval(poly,smooth-x[idx])
            rms=np.sqrt(np.mean((np.polyval(poly,xs-x[idx])-ys)**2))
            p.plot(xs,ys,pen=None,symbol='o',symbolSize=6,symbolBrush=w.accent)
            p.plot(smooth,fitted,pen=pg.mkPen(COLORS[1],width=2.5))
            self.lines.append(('二次拟合',smooth,fitted,COLORS[1],False))
            self.lines[0]=(name,x,y,COLORS[0],(xs[0],xs[-1]))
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
        w.caption.setText(('模拟' if w.sim else '实验')+' · '+'CAB'[j]+'    '+legend)

    def save(self,path,trend=False):
        w=self.w
        i=w.files.currentRow()
        j=w.channel.currentIndex()
        if trend:
            p=w.trend
            lines=w.trends.lines
            title=w.trends.title
            args=(title,p.getAxis('bottom').labelText,p.getAxis('left').labelText,p.viewRange(),lines,[])
        else:
            label=('模拟光谱' if w.sim else '实验光谱')+'  /  Trace '+'CAB'[j]
            if w.nav.currentRow()==2 and self.focus.currentIndex() and not j and self.focus.currentIndex()-1 in w.peaks(i):
                label+='  /  '+self.focus.currentText()
            args=(label,'波长 (nm)','功率 (dBm)' if j else '归一化光谱 (dB)',w.chart.viewRange(),self.lines,self.marks)
        if not any(np.isfinite(r[2]).any() for r in args[-2]):
            raise ValueError('暂无有效曲线')
        write_chart(path,w.journal.prefs['dpi'],*args)

    def export(self,trend=False):
        self.w.stop()
        path,fmt=QFileDialog.getSaveFileName(self,'保存科研图表','trend' if trend else 'spectrum','PNG (*.png);;PDF (*.pdf)')
        if path:
            if not path.lower().endswith(('.png','.pdf')):
                path+='.pdf' if fmt.startswith('PDF') else '.png'
            try:
                self.save(path,trend)
                self.w.status.setText('图表已保存 · '+path)
            except (ValueError,OSError) as exc:
                warning(self,exc)
