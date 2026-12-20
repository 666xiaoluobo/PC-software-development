"""Display, storage and inverse quality preferences."""
import json
from PySide6.QtCore import Qt
import sqlite3
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import (QWidget,QDoubleSpinBox,QComboBox,QLabel,QVBoxLayout,
    QTabWidget,QLineEdit,QFileDialog,QHeaderView,QDialog,QFormLayout,QSpinBox)
from editors import line,action,table,fill,warning
from records import dump,export_rows
DEFAULTS=dict(dark=False,root='',dpi=300,gate_rms=0.,gate_peak=0.)


class Journal:
    def __init__(self,store):
        self.db=store.db
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS preferences(id INTEGER PRIMARY KEY, data TEXT);
        """)
        row=self.db.execute('SELECT data FROM preferences WHERE id=1').fetchone()
        self.prefs={**DEFAULTS,**(json.loads(row[0]) if row else {})}

    def save(self,**changes):
        updated={**self.prefs,**changes}
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO preferences VALUES(1,?)',(dump(updated),))
        self.prefs.update(changes)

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
        self.dpi=combo(['300','600'],'300')
        line(layout,'主题',self.theme,'图表分辨率 DPI',self.dpi,None)
        general=layout
        layout=tab('解算质量')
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
        self.root.setText(p['root'])
        self.dpi.setCurrentText(str(p['dpi']))
        for f,key in zip(self.gates,['gate_rms','gate_peak']):
            f.setValue(p[key])
        self.info.setText('默认目录在下次启动时读取。FIBER_DATA 环境变量优先。')

    def apply(self):
        root=self.root.text().strip()
        if root and not Path(root).is_dir():
            return warning(self,'请选择存在的本地目录')
        w=self.w
        dark=bool(self.theme.currentIndex())
        try:
            w.journal.save(gate_rms=self.gates[0].value(),gate_peak=self.gates[1].value(),dark=dark,root=root,dpi=int(self.dpi.currentText()))
        except sqlite3.Error as e:
            return warning(self,e)
        w.dark=dark
        w.theme(False)
        self.info.setText('已保存。默认目录将在下次启动时读取。')
