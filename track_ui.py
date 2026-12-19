"""Batch controls and explicit mapping from candidate tracks to D1–D4."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QTabWidget,QWidget,QFormLayout,
    QSpinBox,QDoubleSpinBox,QComboBox,QFileDialog,QLineEdit)
from editors import line,action,fill,table,warning
from records import export_rows
from tracking import Tracks,DEFAULTS,AUTO
from filter_panel import FilterPanel


def export_tracks(t,path):
    rows=[['文件','SHA256','轨迹','波长_nm','强度_dB','显著度_dB','半高宽_nm','判定','人工','映射']]
    for source,frame in zip(t.sources,t.frames):
        for k,d in frame.items():
            rows.append([source.path.name,source.digest,f'P{k+1}',d.nm,d.db,
                         '' if d.manual else d.prominence,'' if d.manual else d.width,d.status,
                         int(d.manual),f'D{t.mapping.index(k)+1}' if k in t.mapping else ''])
        if not frame:
            rows.append([source.path.name,source.digest,'','','','','',source.error or '未检出','',''])
    export_rows(path,rows)


def pick(w,event):
    if not w.tracks or w.channel.currentIndex() or event.button()!=Qt.LeftButton:
        return
    key=event.modifiers()
    if key not in (Qt.ControlModifier,Qt.ShiftModifier):
        return
    view=w.chart.getViewBox()
    if not view.sceneBoundingRect().contains(event.scenePos()):
        return
    w.stop()
    nm=view.mapSceneToView(event.scenePos()).x()
    if key==Qt.ShiftModifier:
        edit(w,nm)
        return
    frame=w.tracks.frames[w.files.currentRow()]
    if frame:
        k=min(frame,key=lambda k:abs(frame[k].nm-nm))
        w.trends.checks[k].toggle()
        w.status.setText(f'P{k+1}  '+('已选中' if w.trends.checks[k].isChecked() else '已取消')+' · Ctrl 单击切换轨迹，Shift 单击补选')


def edit(w,nm=None,filters=False):
    w.stop()
    t=w.tracks
    if not t:
        return
    i=w.files.currentRow()
    dlg=QDialog(w)
    dlg.setWindowTitle('全谱寻谷 · '+w.seq[i][0])
    dlg.resize(750,min(525,w.height()-42))
    layout=QVBoxLayout(dlg)
    tabs=QTabWidget()
    layout.addWidget(tabs)
    current=QWidget()
    tabs.addTab(current,'当前帧与人工选谷')
    box=QVBoxLayout(current)
    grid=table(['轨迹','λ nm','C dB','显著度 dB','半高宽 nm','定位状态'])
    fill(grid,[(f'P{k+1}',f'{d.nm:.3f}',f'{d.db:.2f}',*(['—','—'] if d.manual else
          [f'{d.prominence:.2f}',f'{d.width:.2f}']),('人工 ' if d.manual else '')+d.status)
          for k,d in t.frames[i].items()])
    box.addWidget(grid)
    box.addWidget(QLabel('在 C 光谱上 Ctrl 单击切换最近轨迹的显示，Shift 单击添加人工中心。'))
    box.addWidget(QLabel('本帧人工中心取代最小间距内的自动候选，清空可撤销。应用后重新跟踪整批。'))
    centers=QLineEdit()
    values=t.picks.get(str(i),[]).copy()
    if nm is not None:
        values.append(round(nm,6))
    centers.setText(', '.join(map(str,values)))
    line(box,'人工中心 (nm)',centers,action('清空',centers.clear))
    settings=QWidget()
    tabs.addTab(settings,'寻谷与跟踪参数')
    form=QFormLayout(settings)
    fields={}
    labels=['平滑点数（奇数）','最小显著度 (dB)','最小间距 (nm)','显著度搜索半宽 (nm)',
            '最小半高宽 (nm)','最大跟踪位移 (nm)','允许连续缺失帧数']
    for name,label in zip(DEFAULTS,labels):
        spin=QSpinBox() if type(DEFAULTS[name])==int else QDoubleSpinBox()
        spin.setRange(0,101 if name=='smooth' else 50 if name=='gap' else 2000)
        spin.setValue(t.cfg[name])
        if name!="smooth":
            form.addRow(label,spin)
        fields[name]=spin
    def reset():
        for key,v in DEFAULTS.items():
            if key=='smooth': continue
            fields[key].setValue(v)
    form.addRow(action('恢复默认参数',reset))
    mapping=QWidget()
    tabs.addTab(mapping,'第五章四谷映射')
    form=QFormLayout(mapping)
    form.addRow(QLabel('按已核实的物理对应关系，将四条不同轨迹依次分配至 D1～D4。波长须递增。'))
    combos=[]
    for j in range(4):
        field=QComboBox()
        field.addItem('未映射',None)
        for k in range(t.count):
            dip=t.frames[i].get(k)
            field.addItem(f'P{k+1}   '+(f'{dip.nm:.3f} nm' if dip else '本帧缺失'),k)
        if t.mapping:
            field.setCurrentIndex(t.mapping[j]+1)
        form.addRow(f'D{j+1}',field)
        combos.append(field)
    def clear():
        for field in combos:
            field.setCurrentIndex(0)
    form.addRow(action('解除映射',clear))
    form.addRow(QLabel('仅映射完整且四谷均通过双方法检查时允许试算。映射本身不能证明标定适用。'))
    panel=FilterPanel(t,i,fields['smooth'])
    tabs.addTab(panel,'滤波与波段')
    if filters:
        tabs.setCurrentWidget(panel)
    layout.addWidget(QLabel('应用将清除参考与当前标定。修改参数或人工中心会解除映射，请复核新编号后再指定。'))
    def save():
        path,_=QFileDialog.getSaveFileName(dlg,'导出已应用的整批轨迹','全谱轨迹.csv','CSV (*.csv)')
        if path:
            try:
                export_tracks(t,path)
            except (ValueError,OSError) as exc:
                warning(dlg,exc)
    def apply():
        try:
            cfg={k:spin.value() for k,spin in fields.items()}
            picks=t.picks.copy()
            points=[float(v) for v in centers.text().replace('，',',').split(',') if v.strip()]
            if points:
                if t.sources[i].error:
                    raise ValueError('波长网格异常，不能人工选谷')
                picks[str(i)]=points
            else:
                picks.pop(str(i),None)
            ids=[c.currentData() for c in combos if c.currentIndex()]
            process=panel.config()
            if process["method"] in (0,2):
                cfg["smooth"]=t.cfg["smooth"]
            changed=cfg!=t.cfg or picks!=t.picks or process!=t.process
            if changed and ids and ids!=t.mapping:
                raise ValueError('请先应用寻谷参数，再核对轨迹并设置映射')
            new=Tracks(t.sources,dict(cfg=cfg,picks=picks,mapping=[] if changed else ids,process=process))
        except ValueError as exc:
            warning(dlg,exc)
            return
        w.track_settings[w.track_key()]=new.settings()
        dlg.accept()
    line(layout,action('导出当前轨迹 CSV',save),None,action('取消',dlg.reject),action('应用并重新跟踪',apply,True))
    if dlg.exec():
        w.reprocess()
        w.files.setCurrentRow(i)
        if filters and not w.channel.currentIndex():
            w.inspector.view.setCurrentIndex(1 if w.tracks.process['method'] else 0)
        w.status.setText('已更新全谱轨迹 · 存档可保留参数、人工中心和映射')
