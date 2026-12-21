"""Qt editors and local archive browser."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog,
    QDialog, QAbstractItemView, QTabWidget, QSplitter, QTextBrowser)
from PySide6.QtCore import Qt
from records import export_rows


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
        self.query.setPlaceholderText('搜索日期、批次、通道或变量')
        self.query.textChanged.connect(self.refresh)
        self.filter=QComboBox()
        self.filter.addItems(['全部帧','已有试算','无试算'])
        self.filter.currentIndexChanged.connect(self.detail)
        self.restore_button=action('载入复算',self.restore)
        line(layout,self.query,self.filter,self.restore_button,action('导出整批快照',self.export))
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
        self.frames=table(['文件','状态','通道','变量值','特征数','来源','类型'])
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
        self.restore_button.setEnabled(False)
        self.filter.hide()
        if i<0:
            fill(self.frames,[])
            self.info.setText('没有匹配记录。可在分析页点击「存档」保存当前整批。')
            return
        data=self.w.store.get(int(self.list.item(i,0).text()))
        self.snapshot=data
        first=dict(zip(data[0],data[1]))
        self.restore_button.setEnabled(first.get('定位配置') in ('通用分析','仅看原谱','仅回放','全谱寻谷')
                                       and first.get('方法') not in ('模拟','四谷反演'))
        if '分析设置_json' in data[0]:
            self.filter.hide()
            self.frames.setHorizontalHeaderLabels(['文件','状态','通道','变量值','特征数','来源','类型'])
            rows=[dict(zip(data[0],row)) for row in data[1:]]
            fill(self.frames,[[r[k] for k in ['编号','状态','通道','数值','特征数','读数来源','方法']] for r in rows])
            r=rows[0]
            self.info.setText(f"V{r['版本']} · {r['物理量']} {r['单位']} · {r['信号单位']} · {len(rows)} 帧")
            return
        self.filter.show()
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
