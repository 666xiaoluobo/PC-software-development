"""Peak and valley detection controls."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QTabWidget,QWidget,QFormLayout,
    QSpinBox,QDoubleSpinBox,QComboBox,QFileDialog,QLineEdit)
from editors import line,action,fill,table,warning
from records import export_rows
from tracking import Tracks,DEFAULTS,AUTO
from filter_panel import FilterPanel


def export_tracks(t,path):
    channel=t.sources[0].labels[0]
    unit=t.sources[0].units[0]
    rows=[['文件','SHA256','轨迹','波长_nm','强度','显著度','半高宽_nm','判定','人工','通道','单位','极性','读数']]
    for source,frame in zip(t.sources,t.frames):
        for k,d in frame.items():
            rows.append([source.path.name,source.digest,f'P{k+1}',d.nm,d.db,
                         '' if d.manual else d.prominence,'' if d.manual else d.width,d.status,
                         int(d.manual),channel,unit,'峰' if t.peak else '谷','处理谱' if t.use_filtered else '原谱'])
        if not frame:
            rows.append([source.path.name,source.digest,'','','','','',source.error or '未检出','',channel,unit,'峰' if t.peak else '谷','处理谱' if t.use_filtered else '原谱'])
    export_rows(path,rows)


def pick(w,event):
    if not w.tracks or event.button()!=Qt.LeftButton:
        return
    key=event.modifiers()
    if key not in (Qt.ControlModifier,Qt.ShiftModifier):
        return
    view=w.chart.getViewBox()
    if not view.sceneBoundingRect().contains(event.scenePos()):
        return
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
    t=w.tracks
    if not t:
        return
    i=w.files.currentRow()
    dlg=QDialog(w)
    dlg.setWindowTitle('特征提取 · '+w.seq[i][0])
    dlg.resize(750,min(525,w.height()-42))
    layout=QVBoxLayout(dlg)
    tabs=QTabWidget()
    layout.addWidget(tabs)
    current=QWidget()
    tabs.addTab(current,'当前帧与人工选点')
    box=QVBoxLayout(current)
    grid=table(['轨迹','λ nm',w.signal_unit(),'显著度','半高宽 nm','定位状态'])
    fill(grid,[(f'P{k+1}',f'{d.nm:.3f}',f'{d.db:.2f}',*(['—','—'] if d.manual else
          [f'{d.prominence:.2f}',f'{d.width:.2f}']),('人工 ' if d.manual else '')+d.status)
          for k,d in t.frames[i].items()])
    box.addWidget(grid)
    box.addWidget(QLabel('在光谱上 Ctrl 单击切换最近轨迹的显示，Shift 单击添加人工中心。'))
    box.addWidget(QLabel('本帧人工中心取代最小间距内的自动候选，清空可撤销。应用后重新跟踪整批。'))
    centers=QLineEdit()
    values=t.picks.get(str(i),[]).copy()
    if nm is not None:
        values.append(round(nm,6))
    centers.setText(', '.join(map(str,values)))
    line(box,'人工中心 (nm)',centers,action('清空',centers.clear))
    settings=QWidget()
    tabs.addTab(settings,'特征与跟踪参数')
    form=QFormLayout(settings)
    fields={}
    labels=['平滑点数（奇数）','最小显著度','最小间距 (nm)','显著度搜索半宽 (nm)',
            '最小半高宽 (nm)','最大跟踪位移 (nm)','允许连续缺失帧数']
    for name,label in zip(DEFAULTS,labels):
        spin=QSpinBox() if type(DEFAULTS[name])==int else QDoubleSpinBox()
        if isinstance(spin,QDoubleSpinBox):
            spin.setDecimals(5)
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
    panel=FilterPanel(t,i,fields['smooth'])
    tabs.addTab(panel,'滤波与波段')
    if filters:
        tabs.setCurrentWidget(panel)
    layout.addWidget(QLabel('应用后重新处理所选帧并清除参考帧。'))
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
                    raise ValueError('波长网格异常，不能人工选点')
                picks[str(i)]=points
            else:
                picks.pop(str(i),None)
            process=panel.config()
            if process["method"] in (0,2):
                cfg["smooth"]=t.cfg["smooth"]
            new=Tracks(t.sources,dict(cfg=cfg,picks=picks,process=process,peak=t.peak,
                                use_filtered=panel.measure.isChecked()))
        except ValueError as exc:
            warning(dlg,exc)
            return
        w.track_settings[w.track_key()]=new.settings()
        dlg.accept()
    line(layout,action('导出当前轨迹 CSV',save),None,action('取消',dlg.reject),action('应用并重新跟踪',apply,True))
    if dlg.exec():
        w.reprocess()
        w.files.setCurrentRow(i)
        if filters:
            w.inspector.view.setCurrentIndex(1 if w.tracks.process['method'] else 0)
        w.status.setText('已更新全谱轨迹 · 存档可保留参数、人工中心和变量')
