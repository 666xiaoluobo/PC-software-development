"""Qt editors and local archive browser."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog,
    QDialog, QAbstractItemView, QTabWidget, QSplitter, QTextBrowser)
from PySide6.QtCore import Qt
import sqlite3
import numpy as np
import pyqtgraph as pg

from analysis_core import COEFF, VERSION
from records import check_matrix, fit, parse_table, temperatures, export_rows


def line(layout,*widgets):
    box=QHBoxLayout()
    layout.addLayout(box)
    for w in widgets:
        if w is None:
            box.addStretch()
        elif isinstance(w,str):
            box.addWidget(QLabel(w))
        else:
            box.addWidget(w)


def action(text,call,primary=False):
    b=QPushButton(text)
    if primary:
        b.setObjectName('active')
    b.clicked.connect(lambda:call())
    return b


def table(headers):
    t=QTableWidget(0,len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return t


def fill(t,rows,editable=()):
    t.setRowCount(len(rows))
    if editable:
        t.setEditTriggers(QAbstractItemView.AllEditTriggers)
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            cell=QTableWidgetItem(str(value))
            cell.setToolTip(str(value))
            if j not in editable:
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
            t.setItem(i,j,cell)


def warning(w,exc):
    QMessageBox.warning(w,'未完成操作',str(exc))


class TemperatureEditor(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('逐帧温度 · 外部记录')
        self.resize(620,540)
        self.w=w
        self.names=[r[0] for r in w.seq]
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel('输入实际温度（°C）。与参考帧相减得到 ΔT。空白帧不参与补偿。'))
        self.grid=table(['文件名','外部温度 / °C','参考'])
        layout.addWidget(self.grid)
        self.populate(w.temps)
        line(layout,action('导出模板',self.template),action('导入 CSV',self.load),None,
             action('取消',self.reject),action('应用逐帧温度',self.apply,True))

    def populate(self,data):
        fill(self.grid,[[name,data.get(name,''),'参考帧' if i==self.w.ref else ''] for i,name in enumerate(self.names)],(1,))

    def template(self):
        path,_=QFileDialog.getSaveFileName(self,'保存空白模板','temperatures.csv','CSV (*.csv)')
        if path:
            try:
                export_rows(path,[['filename','temp_C']]+[[n,''] for n in self.names])
            except OSError as e:
                warning(self,e)

    def load(self):
        path,_=QFileDialog.getOpenFileName(self,'导入后替换当前表格，点击应用才生效','','CSV (*.csv)')
        if path:
            try:
                self.populate(temperatures(parse_table(path,['filename','temp_C']),self.names))
            except (ValueError,OSError) as e:
                warning(self,e)

    def apply(self):
        try:
            self.w.temps=temperatures([(n,self.grid.item(i,1).text()) for i,n in enumerate(self.names)],self.names)
        except ValueError as e:
            return warning(self,e)
        self.accept()


class Calibration(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w
        self.setObjectName('card')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(14)
        self.batch=QLabel()
        self.batch.setObjectName('heading')
        self.batch.setWordWrap(True)
        layout.addWidget(self.batch)
        self.versions=QComboBox()
        self.versions.setMinimumWidth(235)
        self.versions.currentIndexChanged.connect(self.select)
        self.apply_button=action('应用所选版本',self.activate,True)
        line(layout,'标定版本',self.versions,self.apply_button,None,
             action('返回主页',lambda:w.page(0)))
        self.grid=table(['通道','湿度系数  pm/%RH','温度系数  pm/°C','拟合 RMS  pm'])
        self.grid.itemChanged.connect(self.changed)
        self.grid.setMinimumHeight(145)
        layout.addWidget(self.grid,2)
        layout.addWidget(QLabel('系数对照    /    蓝色为当前编辑值，灰色为第五章名义值'))
        charts=QHBoxLayout()
        layout.addLayout(charts,3)
        self.plots=[]
        for unit in ['pm/%RH','pm/°C']:
            p=pg.PlotWidget(background=None)
            p.setMinimumSize(150,100)
            p.setMouseEnabled(False,False)
            p.setMenuEnabled(False)
            p.hideButtons()
            p.showGrid(y=True,alpha=.16)
            p.setLabel('left',unit)
            charts.addWidget(p)
            self.plots.append(p)
        self.name=QLineEdit()
        self.name.setMaxLength(64)
        self.name.setPlaceholderText('版本说明，例如 12 月复核 / 样品编号')
        line(layout,self.name,action('导入标定点并拟合',self.regress),action('另存版本并应用',self.save,True))
        self.help=QLabel()
        self.help.setWordWrap(True)
        layout.addWidget(self.help)
        self.feedback=QLabel()
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)

    def refresh(self):
        w=self.w
        self.n=1 if w.profile.currentText()=='LPFG S3' else 4
        self.batch.setText('参数标定    /    '+w.scope())
        self.columns=['dRH','dT']+[f'D{i+1}_pm' for i in range(self.n)]
        self.help.setText('双击系数编辑，保存为新版本。导入 CSV 表头为 '+','.join(self.columns)+
                          '。输入独立已知变化量及对应波长位移，至少三组，过原点最小二乘拟合。版本仅在当前批次与定位模板下使用。')
        self.versions.blockSignals(True)
        self.versions.clear()
        self.versions.addItem('第五章 · 名义系数',0)
        for idx,_,batch,label in w.store.list('cal'):
            if batch==w.scope() and w.store.get(idx)['hashes']==w.hashes():
                self.versions.addItem(f'#{idx}   {label}',idx)
        self.versions.setCurrentIndex(max(0,self.versions.findData(w.cal_id)))
        self.versions.blockSignals(False)
        self.select()
        if w.profile.currentIndex()==0 or (w.tracks and not w.tracks.mapping):
            self.feedback.setText('请选择温差补偿模板。')
        for widget in [self.grid,self.name,self.versions,*self.findChildren(QPushButton)]:
            if not isinstance(widget,QPushButton) or widget.text()!='返回主页':
                widget.setEnabled(w.profile.currentIndex()!=0 and not (w.tracks and not w.tracks.mapping))

    def select(self,*_):
        self.apply_button.setEnabled(True)
        idx=self.versions.currentData()
        data=self.w.store.get(idx) if idx else {}
        self.name.setText(data.get('name',''))
        default=COEFF[4:] if self.n==1 else COEFF[:4]
        self.display(data.get('k',default),data.get('points',[]))
        self.feedback.setText('当前使用  '+self.w.cal_label())

    def changed(self,*_):
        self.apply_button.setEnabled(False)
        self.draw()
        self.points=[]
        self.grid.blockSignals(True)
        for i in range(self.n):
            self.grid.item(i,3).setText('—')
        self.grid.blockSignals(False)
        self.feedback.setText('系数已编辑，另存后才参与计算。切换页面或版本将丢弃未保存修改。')

    def display(self,k,points):
        self.points=points
        errors=fit(points,self.n)[1] if points else None
        self.grid.blockSignals(True)
        fill(self.grid,[[f'D{i+1}',str(h),str(t),'—' if errors is None else f'{errors[i]:.4f}']
                        for i,(h,t) in enumerate(k)],(1,2))
        self.grid.blockSignals(False)

        self.draw()

    def draw(self):
        x=np.arange(self.n)
        default=COEFF[4:] if self.n==1 else COEFF[:4]
        for j,p in enumerate(self.plots):
            p.clear()
            p.getAxis('bottom').setTicks([[(i,f'D{i+1}') for i in range(self.n)]])
            for pos in ('left','bottom'):
                p.getAxis(pos).setTextPen('#bed2e5' if self.w.dark else '#415a76')
                p.getAxis(pos).setPen('#8194ae')
            p.addItem(pg.BarGraphItem(x=x-.15,height=default[:,j],width=.27,brush='#98adc5',pen=None))
            try:
                y=[float(self.grid.item(i,j+1).text()) for i in range(self.n)]
                if np.isfinite(y).all() and np.max(np.abs(y))<=1e9:
                    p.addItem(pg.BarGraphItem(x=x+.15,height=y,width=.27,brush='#277de1',pen=None))
            except ValueError:
                pass

    def regress(self):
        path,_=QFileDialog.getOpenFileName(self,'选择标定点','','CSV (*.csv)')
        if path:
            try:
                points=np.asarray(parse_table(path,self.columns),float).tolist()
                k,_=fit(points,self.n)
                self.display(k,points)
                self.apply_button.setEnabled(False)
                self.feedback.setText(f'拟合完成 · {len(points)} 组标定点。请核对残差后另存。')
            except (ValueError,OSError) as exc:
                warning(self,exc)

    def save(self):
        w=self.w
        try:
            name=self.name.text().strip()
            if not name:
                raise ValueError('请输入版本说明')
            k=check_matrix([[self.grid.item(i,j).text() for j in (1,2)] for i in range(self.n)],self.n)
            data=dict(name=name,k=k.tolist(),hashes=w.hashes(),points=self.points,version=VERSION)
            idx=w.store.add('cal',w.scope(),name,data)
            w.cal_id=idx
            w.k=k
            self.refresh()
            w.render()
        except (ValueError,sqlite3.Error) as exc:
            warning(self,exc)

    def activate(self):
        self.select()
        w=self.w
        w.cal_id=self.versions.currentData()
        w.k=np.array(w.store.get(w.cal_id)['k']) if w.cal_id else None
        self.feedback.setText('已应用  '+w.cal_label())
        w.render()


class History(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w
        self.setObjectName('card')
        layout=QVBoxLayout(self)
        self.tabs=QTabWidget()
        layout.addWidget(self.tabs)
        page=QWidget()
        self.tabs.addTab(page,'已存批次')
        self.tabs.addTab(w.details,'本地光谱索引')
        layout=QVBoxLayout(page)
        self.query=QLineEdit()
        self.query.setPlaceholderText('搜索日期、批次、方法或标定版本')
        self.query.textChanged.connect(self.refresh)
        self.filter=QComboBox()
        self.filter.addItems(['全部帧','已有试算','无试算'])
        self.filter.currentIndexChanged.connect(self.detail)
        line(layout,self.query,self.filter,action('载入复算',self.restore),action('导出整批快照',self.export))
        split=QSplitter(Qt.Vertical)
        layout.addWidget(split)
        self.list=table(['记录','保存时间','批次','分析 / 版本'])
        self.list.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeToContents)
        self.list.currentCellChanged.connect(self.detail)
        split.addWidget(self.list)
        sub=QWidget()
        area=QVBoxLayout(sub)
        self.info=QLabel()
        self.info.setWordWrap(True)
        area.addWidget(self.info)
        self.frames=table(['文件','定位','温度 °C','ΔT °C','ΔRH %RH','RMS pm','说明'])
        self.frames.horizontalHeader().setSectionResizeMode(6,QHeaderView.ResizeToContents)
        area.addWidget(self.frames)
        split.addWidget(sub)
        split.setSizes([220,340])
        self.footer=QLabel()
        layout.addWidget(self.footer)

    def refresh(self,*_):
        rows=self.w.store.list('run',self.query.text().strip())
        self.list.blockSignals(True)
        self.list.setCurrentCell(-1,-1)
        fill(self.list,[[idx,date[:19].replace('T',' '),batch,label] for idx,date,batch,label in rows])
        self.list.blockSignals(False)
        if rows:
            self.list.setCurrentCell(0,0)
        else:
            self.detail()
        self.footer.setText(f'{len(rows)} 条记录    ·    数据保存在本机，悬停查看路径')
        self.footer.setToolTip(str(self.w.store.path))

    def detail(self,*_):
        i=self.list.currentRow()
        self.snapshot=None
        if i<0:
            fill(self.frames,[])
            self.info.setText('没有匹配记录。可在分析页点击「存档」保存当前整批。')
            return
        data=self.w.store.get(int(self.list.item(i,0).text()))
        self.snapshot=data
        if '分析设置_json' in data[0]:
            self.filter.setEnabled(False)
            self.frames.setHorizontalHeaderLabels(['文件','状态','通道','变量值','特征数','来源','类型'])
            rows=[dict(zip(data[0],row)) for row in data[1:]]
            fill(self.frames,[[r[k] for k in ['编号','状态','通道','数值','特征数','读数来源','方法']] for r in rows])
            r=rows[0]
            self.info.setText(f"V{r['版本']} · {r['物理量']} {r['单位']} · {r['信号单位']} · {len(rows)} 帧")
            return
        self.filter.setEnabled(True)
        self.frames.setHorizontalHeaderLabels(['文件','定位','温度 °C','ΔT °C','ΔRH %RH','RMS pm','说明'])
        rows=[]
        for raw in data[1:]:
            r=dict(zip(data[0],raw))
            ok=r['试算ΔRH_%RH']!=''
            if self.filter.currentIndex() and (self.filter.currentIndex()==1)!=ok:
                continue
            cells=[r[key] for key in ['编号','状态','外部温度_°C','试算ΔT_°C','试算ΔRH_%RH','残差RMS_pm','说明']]
            if r['方法']=='模拟':
                cells[3:5]=[r['模拟ΔT_°C'],r['模拟ΔRH_%RH']]
            rows.append([f'{v:.4f}' if isinstance(v,float) else v if v!='' else '—' for v in cells])
        self.info.setText(f"V{r['版本']}    /    参考 {r['参考文件'] or '—'}    /    {r['标定']}    /    {len(rows)} 帧")
        fill(self.frames,rows)

    def export(self):
        if not self.snapshot:
            return
        path,_=QFileDialog.getSaveFileName(self,'历史整批导出','history.csv','CSV (*.csv)')
        if path:
            try:
                export_rows(path,self.snapshot)
            except OSError as exc:
                warning(self,exc)

    def restore(self):
        if self.snapshot:
            try:
                self.w.restore(self.snapshot)
            except (ValueError,KeyError,OSError,StopIteration) as exc:
                warning(self,exc or '无法恢复快照')
