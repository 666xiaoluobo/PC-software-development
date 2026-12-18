import sys
import csv
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
import pyqtgraph as pg
from spectra import read, simulate, rows, GROUPS, np

def button(label, action):
    b = QPushButton(label)
    b.clicked.connect(lambda: action())
    return b

def panel(parent, stretch=0, horizontal=False, name='card'):
    frame = QFrame()
    frame.setObjectName(name)
    parent.addWidget(frame,stretch)
    box = (QHBoxLayout if horizontal else QVBoxLayout)(frame)
    box.setContentsMargins(14,12,14,12)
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
        self.setWindowTitle('光纤温湿度监测系统  ·  交互原型 V0.2.1')
        area = self.screen().availableGeometry()
        self.resize(min(1440,area.width()-18),min(880,area.height()-48))
        self.data = read()
        self.model = simulate()
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda:self.step(1))
        self.dark = False
        self.sim = False
        root = QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        side = panel(root,name='rail')
        title(side,'∿  光纤传感')
        side.addSpacing(20)
        self.nav = QListWidget()
        self.nav.setFixedWidth(130)
        self.nav.addItems(['01    监测主页','02    实验回放','03    光谱分析','04    参数标定','05    历史数据','06    设备管理','07    系统设置'])
        side.addWidget(self.nav)
        side.addWidget(QLabel('  LOCAL    /    V0.2.1'))
        body = panel(root,1,name='base')
        head = panel(body,horizontal=True)
        title(head,'光纤温湿度监测系统')
        head.addStretch()
        self.local = button('实验回放',lambda:self.mode(False))
        self.fake = button('模拟采集',lambda:self.mode(True))
        head.addWidget(self.local)
        head.addWidget(self.fake)
        head.addWidget(button('GPIB · 未验证',lambda:self.nav.setCurrentRow(5)))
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
        plots = QVBoxLayout()
        mid.addLayout(plots,1)
        bar = panel(plots,horizontal=True)
        bar.addWidget(button('☰  序列',lambda:self.drawer.setVisible(self.drawer.isHidden())))
        self.group = QComboBox()
        self.group.addItems(GROUPS.values())
        bar.addWidget(self.group)
        bar.addStretch()
        self.info = QLabel()
        bar.addWidget(self.info)
        self.channel = QComboBox()
        self.channel.addItems(['C   归一化','A   输出','B   参考'])
        bar.addWidget(self.channel)
        box = panel(plots,5)
        self.caption = title(box,'')
        self.chart = pg.PlotWidget()
        box.addWidget(self.chart)
        box = panel(plots,3)
        self.trendlabel = title(box,'')
        self.trend = pg.PlotWidget()
        box.addWidget(self.trend)
        for p in [self.chart,self.trend]:
            p.hideButtons()
            p.setMenuEnabled(False)
            p.showGrid(x=True,y=True,alpha=.18)
            p.setMinimumSize(320,100)
        ctrl = panel(plots,horizontal=True)
        ctrl.addWidget(button('上一帧',lambda:self.step(-1)))
        self.play = button('播放',self.toggle)
        self.play.setObjectName('active')
        ctrl.addWidget(self.play)
        ctrl.addWidget(button('下一帧',lambda:self.step(1)))
        self.seek = QSlider(Qt.Horizontal)
        ctrl.addWidget(self.seek,1)
        self.counter = QLabel()
        ctrl.addWidget(self.counter)
        self.speed = QComboBox()
        self.speed.addItems(['0.5×','1×','2×','4×'])
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(lambda i:self.timer.setInterval(2000>>i))
        self.timer.setInterval(1000)
        ctrl.addWidget(self.speed)
        ctrl.addWidget(button('导出',self.export))
        right = QVBoxLayout()
        mid.addLayout(right)
        self.metrics = []
        for name in ['湿度变化   ΔRH','温度变化   ΔT']:
            box = panel(right)
            box.parentWidget().setFixedWidth(235)
            title(box,name)
            val = QLabel()
            self.metrics.append(val)
            box.addWidget(val)
        box = panel(right,1)
        self.state = title(box,'')
        self.values = QLabel()
        box.addWidget(self.values)
        box.addStretch()
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setFixedWidth(202)
        box.addWidget(self.note)
        box.addWidget(button('查看标定系数',lambda:self.nav.setCurrentRow(3)))
        self.details = QTextBrowser()
        self.stack.addWidget(self.details)
        self.files.currentRowChanged.connect(self.render)
        self.seek.valueChanged.connect(self.files.setCurrentRow)
        self.channel.currentIndexChanged.connect(self.render)
        self.group.currentIndexChanged.connect(self.reload)
        self.nav.currentRowChanged.connect(self.page)
        self.nav.setCurrentRow(0)
        self.mode(False)
        self.files.setCurrentRow(1)
        self.theme(False)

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
        bg,card,ink,line,accent = ('#101923','#172536','#e4f0fc','#344659','#51e3ce') if self.dark else ('#edf2f8','#ffffff','#183251','#dce5ef','#1168d8')
        self.accent = accent
        self.setStyleSheet(f"""
        QWidget {{color:{ink};background:transparent;}}
        Window,#base {{background:{bg};}}
        #card,QTextBrowser {{background:{card};border:1px solid {line};border-radius:10px;}}
        #rail {{background:#102d50;}}
        #rail * {{color:#e0efff;}}
        #heading {{font-size:17px;font-weight:bold;}}
        QPushButton,QComboBox {{padding:7px 10px;border:1px solid {line};border-radius:6px;}}
        QComboBox QAbstractItemView {{background:{card};}}
        QListWidget {{border:none;outline:none;}}
        QListWidget::item {{padding:12px 6px;border-radius:6px;}}
        QPushButton:hover,QListWidget::item:hover {{background:#3475ac;color:white;}}
        QListWidget::item:selected,#active {{background:#1464cd;color:white;}}
        QTextBrowser {{padding:24px;font-size:16px;}}
        """)
        for val,color in zip(self.metrics,[accent,'#ef8b31' if self.dark else '#c15c09']):
            val.setStyleSheet(f'color:{color};font-size:26px;font-weight:bold')
        for p in [self.chart,self.trend]:
            p.setBackground(card)
            for axis in ['left','bottom']:
                a = p.getAxis(axis)
                a.setPen('#8194ae')
                a.setTextPen(ink)
        self.render()

    def mode(self,sim):
        self.sim = sim
        self.nav.setCurrentRow(0)
        self.group.setVisible(not sim)
        self.channel.setCurrentIndex(0)
        self.channel.setVisible(not sim)
        for b,on in [(self.local,not sim),(self.fake,sim)]:
            b.setStyleSheet('background:#1165cd;color:white' if on else '')
        self.reload()

    def reload(self):
        self.stop()
        self.seq = self.model if self.sim else self.data[list(GROUPS)[self.group.currentIndex()]]
        self.files.clear()
        self.files.addItems([f[0] for f in self.seq])
        self.seek.setRange(0,len(self.seq)-1)
        self.files.setCurrentRow(0)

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

    def step(self,delta):
        self.seek.setValue(self.seek.value()+delta)
        if self.seek.value()==self.seek.maximum():
            self.stop()

    def render(self,*_):
        i = self.files.currentRow()
        if i<0 or not hasattr(self,'accent'):
            return
        self.seek.setValue(i)
        f = self.seq[i]
        name,x,channels,z,state = f[:5]
        j = self.channel.currentIndex()
        if j>=len(channels):
            return
        self.counter.setText(f'{i+1} / {len(self.seq)}')
        self.info.setText(f'{name}    ·    {len(x)} 点')
        self.caption.setText(('模拟采集    /    ' if self.sim else '本地原谱    /    ')+['归一化光谱 C','输出光谱 A','参考光谱 B'][j])
        p = self.chart
        p.clear()
        p.setLabel('bottom','波长  (nm)')
        p.setLabel('left','dBm' if j else 'dB')
        p.plot(x,channels[j],pen=pg.mkPen(self.accent,width=1.6))
        if not j:
            for k,v in enumerate(z):
                y = np.interp(v,x,channels[0])
                p.plot([v],[y],symbol='o',symbolBrush='#ee9039',symbolPen=None,symbolSize=8)
                tag = pg.TextItem('D'+str(k+1),color=self.accent,anchor=(0.5,0))
                p.addItem(tag)
                tag.setPos(v,y)
        p.setXRange(x.min(),x.max(),padding=.01)
        p.setYRange(min(channels[j]),max(channels[j]),padding=.14)
        self.state.setText(state+'   ·   '+str(len(z))+' 谷')
        self.values.setText('谷号            波长 / nm\n\n'+'\n\n'.join(f'D{k+1}             {v:.3f}' for k,v in enumerate(z)))
        self.note.setText('模拟数据 · 读数为模型输入，谷位为设定中心。' if self.sim else '第五章 V0.1  /  五点均值定位、11 点拟合。\n\n未绑定有效标定与参考工况，暂不输出温湿度。')
        for k,u in enumerate([' %RH',' °C']):
            self.metrics[k].setText((f'{f[5+k]:+.2f}' if self.sim else '—')+u)
        t = self.trend
        t.clear()
        self.trendlabel.setText('模拟设定    /    ΔRH (%RH)   ·   ΔT (°C)' if self.sim else 'D1 波长变化    /    相对首个有效定位帧')
        t.setLabel('bottom','序号')
        t.setLabel('left','设定值' if self.sim else 'nm')
        ids = np.arange(1,i+2)
        if self.sim:
            for k,color in enumerate([self.accent,'#e5842a']):
                t.plot(ids,[r[5+k] for r in self.seq[:i+1]],pen=pg.mkPen(color,width=2))
        else:
            ref = next(r[3][0] for r in self.seq if len(r[3]))
            diff = [r[3][0]-ref if len(r[3]) else np.nan for r in self.seq[:i+1]]
            t.plot(ids,diff,pen=pg.mkPen(self.accent,width=2),symbol='o',symbolSize=6,symbolBrush=self.accent,connect='finite')
        t.setXRange(1,len(self.seq),padding=.02)
        t.enableAutoRange('y')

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

    def save(self,path):
        with open(path,'x',encoding='utf-8-sig',newline='') as out:
            w = csv.writer(out)
            w.writerow(['来源','编号','状态','D1_nm','D2_nm','D3_nm','D4_nm','模拟ΔRH_%RH','模拟ΔT_°C'])
            for f in self.seq:
                w.writerow(['模拟' if self.sim else self.group.currentText(),f[0],f[4],*f[3],*(['']*(4-len(f[3]))),*(f[5:] or ['',''])])

    def page(self,i):
        self.stop()
        self.stack.setCurrentIndex(int(i>=3))
        if i<3:
            self.drawer.setVisible(i==1)
            if i==1 and self.sim:
                self.mode(False)
                self.nav.setCurrentRow(1)
            if i==2:
                self.channel.setCurrentIndex(0)
            self.trend.parentWidget().setVisible(i!=2)
            return
        if i==3:
            content = '第五章 V0.1　/　只读名义系数　/　未绑定实验批次<br><br>通道　　湿度 (pm/%RH)　　 温度 (pm/°C)<br>'
            for r in rows('coefficients'):
                content += f"<p>{r['channel']}　　　 {r['H']}　　　　　　 {r['T']}</p>"
            content += 'S 通道温度系数仅供假设配对。'
        elif i==4:
            content = '本地光谱索引　/　第五章已校验的 40 份原谱'
            for group,seq in self.data.items():
                content += '<h3>'+GROUPS[group]+'</h3>'+'<br>'.join(r[0]+'　　　　 '+r[4] for r in seq)
        elif i==5:
            content = '本地文件　　可用<p>模拟采集　　离线合成 61 帧，使用 MI 名义系数</p><hr><h3>GPIB　/　未实机验证</h3>Agilent 86142B　　GPIB0::23::INSTR（示例地址）<p>当前原型不向设备发送命令。</p>'
        else:
            content = '主题　　通过顶部按钮切换浅色与深色<p>全屏　　F11 切换，Esc 退出</p><p>回放速度　　1× 每秒显示一帧，仅控制展示节奏。</p><p>数据源　　第五章 manifest.csv 及 features.csv，启动时校验原谱 SHA-256。</p>'
        self.details.setHtml('<h2>'+self.nav.item(i).text()+'</h2><hr><br>'+content)

if __name__=='__main__':
    app = QApplication(sys.argv)
    app.setFont(QFont('Microsoft YaHei UI',10))
    win = Window()
    win.show()
    sys.exit(app.exec())
