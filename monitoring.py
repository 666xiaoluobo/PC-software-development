"""Preferences, deterministic simulation controls and local alarm journal."""
import json
from PySide6.QtCore import Qt
import sqlite3
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import (QWidget,QDoubleSpinBox,QComboBox,QLabel,QVBoxLayout,
    QTabWidget,QLineEdit,QFileDialog,QHeaderView,QDialog,QFormLayout,QSpinBox)
from editors import line,action,table,fill,warning
from records import dump,export_rows
from spectra import DEFAULT_SIM

DEFAULTS=dict(dark=False,root='',speed=1,dpi=300,rh=0.,temp=0.,rms=0.,gate_rms=0.,gate_peak=0.,sim=DEFAULT_SIM)


def issues(state,reason,values,rms,prefs):
    out=[]
    if state not in ('仅回放','两法一致','模型设定','全谱跟踪'):
        out.append(state)
    if any(v in reason for v in ('缺失','超出','拦截','不适用')):
        out.append(reason)
    for v,key,unit in zip([*values,rms],('rh','temp','rms'),('|ΔRH| %RH','|ΔT| °C','RMS pm')):
        limit=prefs[key]
        if limit>0 and v is not None and abs(v)>limit:
            out.append(f'{unit}   {abs(v):.3f} > {limit:g}')
    return out


class Journal:
    def __init__(self,store):
        self.db=store.db
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS preferences(id INTEGER PRIMARY KEY, data TEXT);
          CREATE TABLE IF NOT EXISTS alarms(id INTEGER PRIMARY KEY, created TEXT, batch TEXT,
              frame TEXT, message TEXT, ack TEXT DEFAULT '');
        """)
        row=self.db.execute('SELECT data FROM preferences WHERE id=1').fetchone()
        self.prefs={**DEFAULTS,**(json.loads(row[0]) if row else {})}
        self.previous=None

    def save(self,**changes):
        updated={**self.prefs,**changes}
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO preferences VALUES(1,?)',(dump(updated),))
        self.prefs.update(changes)

    def record(self,batch,frame,messages):
        event=(batch,frame,'；'.join(messages))
        if messages and self.previous!=event:
            with self.db:
                self.db.execute('INSERT INTO alarms(created,batch,frame,message) VALUES(?,?,?,?)',
                                (datetime.now().isoformat(timespec='seconds'),*event))
        self.previous=event

    def query(self,text='',pending=False):
        return self.db.execute("""SELECT id,created,batch,frame,message,ack FROM alarms WHERE
            instr(lower(batch||' '||frame||' '||message||' '||created),lower(?))>0 AND
            (?=0 OR ack='') ORDER BY id DESC""",(text,int(pending))).fetchall()

    def acknowledge(self,idx):
        with self.db:
            self.db.execute("UPDATE alarms SET ack=? WHERE id=? AND ack=''",
                            (datetime.now().isoformat(timespec='seconds'),idx))


def spin(val,lo,hi,unit='',integer=False):
    field=QSpinBox() if integer else QDoubleSpinBox()
    field.setRange(lo,hi)
    field.setSuffix(unit)
    field.setValue(val)
    field.setMinimumWidth(115)
    return field


def combo(items,value):
    field=QComboBox()
    field.addItems(items)
    field.setCurrentText(value)
    return field


class Simulation(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('模拟采集参数')
        self.setMinimumWidth(410)
        area=QVBoxLayout(self)
        form=QFormLayout()
        area.addLayout(form)
        c=w.sim_config
        self.fields={
            'wave':combo(['正弦','斜坡','阶跃'],c['wave']),
            'humidity':spin(c['humidity'],-50,50,' %RH'),
            'temperature':spin(c['temperature'],-50,50,' °C'),
            'period':spin(c['period'],100,60000,' ms',True),
            'frames':spin(c['frames'],11,600,' 帧',True),
            'noise':spin(c['noise'],0,5,' dB'),
            'seed':spin(c['seed'],0,999999,'',True),
            'fault':combo(['正常','D3 失谷','噪声突增'],c['fault'])}
        for label,field in zip(['变化方式','湿度变化幅度','温度变化幅度','采样间隔','序列长度','噪声标准差','随机种子','异常场景'],self.fields.values()):
            form.addRow(label,field)
        area.addWidget(QLabel('异常在序列进度 45%～55% 注入。播放倍速不改变模型时间。'))
        line(area,action('取消',self.reject),None,action('生成并保存设置',self.accept,True))

    def config(self):
        return {key:v.currentText() if isinstance(v,QComboBox) else v.value() for key,v in self.fields.items()}


class Settings(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w
        self.setObjectName('card')
        layout=QVBoxLayout(self)
        outer=layout
        tabs=QTabWidget()
        outer.addWidget(tabs)
        def tab(name):
            page=QWidget()
            tabs.addTab(page,name)
            area=QVBoxLayout(page)
            area.setSpacing(10)
            return area
        layout=tab('常规与存储')
        def section(text):
            title=QLabel(text)
            title.setObjectName('heading')
            layout.addWidget(title)
        section('显示与启动')
        self.root=QLineEdit()
        self.root.setPlaceholderText('留空使用项目数据目录，重启生效')
        line(layout,'默认目录',self.root,action('选择目录',self.choose))
        self.theme=combo(['浅色','深色'],'浅色')
        self.speed=combo(['0.5×','1×','2×','4×'],'1×')
        self.dpi=combo(['300','600'],'300')
        line(layout,'主题',self.theme,'默认倍速',self.speed,'图表分辨率 DPI',self.dpi,None)
        general=layout
        layout=tab('报警与解算拦截')
        section('报警阈值')
        self.limits=[spin(0,0,10000,u) for u in [' %RH',' °C',' pm']]
        line(layout,'|ΔRH|',self.limits[0],'|ΔT|',self.limits[1],'残差 RMS',self.limits[2],None)
        layout.addWidget(QLabel('设为 0 关闭对应数值报警。阈值用于相对变化量，模拟与试算共用。失谷、定位异常和缺温仍会提示。'))
        section('四谷解算拦截   /   适用于四谷反演和四谷温差补偿')
        self.gates=[spin(0,0,100000,' pm') for _ in range(2)]
        line(layout,'回代 RMS',self.gates[0],'最大单谷绝对残差',self.gates[1],None)
        tip=QLabel('超过任一已启用的上限时保留诊断并隐藏试算值。0 表示关闭。请依据本批标定与噪声设定。')
        tip.setWordWrap(True)
        layout.addWidget(tip)
        layout.addStretch()
        layout=general
        section('本地存储')
        path=QLabel(str(w.store.path))
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        path.setWordWrap(True)
        layout.addWidget(path)
        layout.addStretch()
        layout=outer
        line(layout,action('恢复默认值',lambda:self.load(DEFAULTS)),None,action('保存并应用',self.apply,True))
        self.info=QLabel()
        layout.addWidget(self.info)

    def choose(self):
        path=QFileDialog.getExistingDirectory(self,'选择光谱根目录')
        if path:
            self.root.setText(path)

    def load(self,p):
        self.theme.setCurrentIndex(int(p['dark']))
        self.speed.setCurrentIndex(p['speed'])
        self.root.setText(p['root'])
        self.dpi.setCurrentText(str(p['dpi']))
        for f,key in zip(self.gates,['gate_rms','gate_peak']):
            f.setValue(p[key])
        for f,key in zip(self.limits,['rh','temp','rms']):
            f.setValue(p[key])
        self.info.setText('默认目录在下次启动时读取。FIBER_DATA 环境变量优先。')

    def apply(self):
        root=self.root.text().strip()
        if root and not Path(root).is_dir():
            return warning(self,'请选择存在的本地目录')
        w=self.w
        dark=bool(self.theme.currentIndex())
        try:
            w.journal.save(gate_rms=self.gates[0].value(),gate_peak=self.gates[1].value(),dark=dark,speed=self.speed.currentIndex(),root=root,dpi=int(self.dpi.currentText()),
                           **dict(zip(['rh','temp','rms'],[v.value() for v in self.limits])))
        except sqlite3.Error as e:
            return warning(self,e)
        w.speed.setCurrentIndex(self.speed.currentIndex())
        w.dark=dark
        w.theme(False)
        self.info.setText('已保存。默认目录将在下次启动时读取。')


class Alarms(QWidget):
    headers=['编号','记录时间','来源 / 批次','帧','报警内容','确认时间']

    def __init__(self,w):
        super().__init__()
        self.log=w.journal
        self.setObjectName('card')
        box=QVBoxLayout(self)
        self.search=QLineEdit()
        self.search.setPlaceholderText('搜索日期、批次、文件名或报警内容')
        self.filter=combo(['全部记录','未确认'],'全部记录')
        line(box,self.search,self.filter,action('确认选中',self.ack,True),action('导出筛选结果',self.export))
        self.grid=table(self.headers)
        for i in (0,1,3,5):
            self.grid.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeToContents)
        box.addWidget(self.grid)
        self.info=QLabel()
        box.addWidget(self.info)
        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)

    def refresh(self,*_):
        self.rows=self.log.query(self.search.text().strip(),self.filter.currentIndex()==1)
        fill(self.grid,self.rows)
        self.grid.setCurrentCell(-1,-1)
        self.info.setText(f'{len(self.rows)} 条记录  ·  {sum(not row[-1] for row in self.rows)} 条未确认    |    确认仅标记已查看，不改变解算状态。')

    def ack(self):
        i=self.grid.currentRow()
        if i>=0:
            self.log.acknowledge(self.rows[i][0])
            self.refresh()

    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'导出报警记录','alarms.csv','CSV (*.csv)')
        if path:
            try:
                export_rows(path,[self.headers,*self.rows])
            except OSError as exc:
                warning(self,exc)
