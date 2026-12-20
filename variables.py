"""Per-file independent values and explicit column selection."""
import csv
import math
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QLineEdit,QComboBox,
    QFileDialog,QFormLayout)
from editors import action,table,line,fill,warning
from records import export_rows,parse_table

HEAD=['文件名','物理量','单位','数值']


def number(text):
    value=float(text)
    if not math.isfinite(value):
        raise ValueError('数值必须有限')
    return value


def variable_rows(rows,names):
    values={}
    seen=set()
    labels=set()
    for file,name,unit,value in rows:
        if file not in names or file in seen:
            raise ValueError('文件名不匹配或重复 '+file)
        seen.add(file)
        labels.add((name.strip(),unit.strip()))
        if value.strip():
            values[file]=number(value)
    if len(labels)!=1:
        raise ValueError('同一批次请使用统一的物理量与单位')
    name,unit=labels.pop()
    if not name:
        raise ValueError('请填写物理量名称')
    return name,unit or '1',values


def edit(w):
    dlg=QDialog(w)
    dlg.setWindowTitle('实验变量')
    dlg.resize(570,min(540,w.height()-45))
    layout=QVBoxLayout(dlg)
    names=[f[0] for f in w.seq]
    name,unit,start,step=[QLineEdit() for _ in range(4)]
    name.setMaxLength(40)
    unit.setMaxLength(18)
    name.setPlaceholderText('如 位移')
    unit.setPlaceholderText('如 mm')
    start.setText('0')
    step.setText('1')
    for field in (start,step):
        field.setMaximumWidth(100)
    line(layout,'物理量',name,'单位',unit)
    grid=table(['文件名','数值'])
    def show(label,u,values):
        name.setText(label)
        unit.setText(u)
        fill(grid,[(n,values.get(n,'')) for n in names],(1,))
    show(*w.variable())
    def collect():
        return variable_rows([(n,name.text(),unit.text(),grid.item(i,1).text())
                              for i,n in enumerate(names)],names)
    def run(mode):
        try:
            if mode=='生成':
                a,b=number(start.text()),number(step.text())
                fill(grid,[(n,format(a+b*i,'.15g')) for i,n in enumerate(names)],(1,))
            elif mode=='导入':
                path,_=QFileDialog.getOpenFileName(dlg,'按文件名导入变量','','CSV (*.csv)')
                if path:
                    show(*variable_rows(parse_table(path,HEAD),names))
            else:
                label,u,data=collect()
                if mode=='导出':
                    path,_=QFileDialog.getSaveFileName(dlg,'另存为','实验变量.csv','CSV (*.csv)')
                    if path:
                        export_rows(path,[HEAD,*[[n,label,u,data.get(n,'')] for n in names]])
                else:
                    w.set_variable(label,u,data)
                    dlg.accept()
        except (OSError,ValueError) as exc:
            warning(dlg,exc)
    line(layout,'起点',start,'步长',step,action('等间隔生成',lambda:run('生成')),None)
    layout.addWidget(QLabel('按所选文件顺序生成，也可直接编辑。未知值留空，重复工况保留。'))
    layout.addWidget(grid)
    line(layout,action('导入 CSV',lambda:run('导入')),action('导出 CSV',lambda:run('导出')),
         None,action('取消',dlg.reject),action('应用',lambda:run('应用'),True))
    if dlg.exec():
        w.render()


def map_columns(w):
    path,_=QFileDialog.getOpenFileName(w,'选取一份示例 · 读取所在目录同表头文件','','CSV (*.csv)')
    if not path:
        return
    try:
        with open(path,encoding='utf-8-sig') as stream:
            header=stream.readline().strip()
            labels=next(csv.reader([header]))
            example=next(csv.reader([stream.readline()]))
        if len(labels)<2 or len(example)!=len(labels) or header.startswith('MOCK_'):
            raise ValueError('请使用有表头的实验光谱 CSV')
    except (ValueError,OSError,csv.Error) as exc:
        return warning(w,exc)
    dlg=QDialog(w)
    dlg.setWindowTitle('自定义导入 · 同目录及子目录')
    form=QFormLayout(dlg)
    x,y,scale,unit=[QComboBox() for _ in range(4)]
    for field in (x,y):
        field.addItems([f'{i+1}. {n[:22]}   {v[:18]}' for i,(n,v) in enumerate(zip(labels,example))])
    y.setCurrentIndex(1)
    scale.addItems(['nm','m','μm'])
    unit.addItems(['a.u.','dB','dBm','mW','%'])
    for key,field in zip(['波长列','测量值列','波长单位','信号单位'],[x,y,scale,unit]):
        form.addRow(key,field)
    form.addRow(action('读取同表头文件',dlg.accept,True))
    if dlg.exec():
        if x.currentIndex()==y.currentIndex():
            return warning(w,ValueError('请选择不同的数据列'))
        w.load_root(Path(path).parent,mapping=dict(header=header,x=x.currentIndex(),y=y.currentIndex(),
                    scale=[1,1e9,1e3][scale.currentIndex()],unit=unit.currentText()))
