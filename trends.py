from dipfit import fit_tracks
"""Explicit metric selection and synchronized dip overlays."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import (QComboBox,QPushButton,QMenu,QDialog,QVBoxLayout,
    QFileDialog,QLabel,QMessageBox,QSizePolicy)
from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup
from analysis_core import COEFF
from dipfit import HEAD,conditions,fit_batch,rank
from editors import action,table,fill,line,warning
from figures import COLORS
from records import parse_table,export_rows

METRICS=['选择分析指标','波长变化','特征波长','谷底强度','全谱最低值','温湿度变化','残差 RMS','湿度拟合','温度拟合']


class Trends:
    def __init__(self,w,heading):
        self.w=w
        self.inputs={}
        self.metric=QComboBox()
        self.metric.addItems(METRICS)
        self.metric.setToolTip('手动选择趋势指标，拟合使用整批，其余显示至当前帧')
        heading.addWidget(self.metric)
        self.choose=QPushButton('多谷')
        self.choose.setToolTip('勾选显示的 Dip，点击右侧彩色谷号查看排序依据与拟合参数')
        self.menu=QMenu(self.choose)
        self.choose.setMenu(self.menu)
        heading.addWidget(self.choose)
        self.checks=[]
        self.divider=self.menu.addSeparator()
        self.menu.addAction('全部谷位',self.all_dips)
        self.menu.addAction('清空勾选',self.clear_dips)
        self.menu.addSeparator()
        self.order=QActionGroup(self.menu)
        for label in ('按湿度灵敏度排序','按温度灵敏度排序'):
            item=self.menu.addAction(label)
            item.setCheckable(True)
            self.order.addAction(item)
        self.order.actions()[0].setChecked(True)
        self.order.triggered.connect(lambda *_:w.render())
        self.response=QPushButton('Δλ')
        response_menu=QMenu(self.response)
        self.response.setMenu(response_menu)
        self.yaxis=QActionGroup(response_menu)
        for label in ('波长变化 Δλ (pm)','谐振波长 λ (nm)','谷底强度 C (dB)'):
            item=response_menu.addAction(label)
            item.setCheckable(True)
            self.yaxis.addAction(item)
        self.yaxis.actions()[0].setChecked(True)
        response_menu.addSeparator()
        self.errors=response_menu.addAction('显示残差')
        self.errors.setCheckable(True)
        self.errors.toggled.connect(w.render)
        self.yaxis.triggered.connect(lambda *_:w.render())
        response_menu.addAction('导出拟合参数 CSV',self.export_fits)
        self.response.setToolTip('选择拟合量、切换残差或导出拟合参数')
        heading.addWidget(self.response)
        self.edit=action('工况',self.edit_inputs)
        heading.addWidget(self.edit)
        self.info=QLabel()
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.info.setAlignment(Qt.AlignCenter)
        self.info.setStyleSheet("font-size:12px;font-weight:bold;")
        self.info.linkActivated.connect(lambda _:self.details())
        heading.addWidget(self.info,1)
        self.metric.currentIndexChanged.connect(w.render)

    def reset_tracks(self,prefix,n):
        for old in self.checks:
            self.menu.removeAction(old)
            old.deleteLater()
        self.checks=[]
        self.prefix=prefix
        for i in range(n):
            item=self.menu.addAction(prefix+str(i+1))
            self.menu.insertAction(self.divider,item)
            item.setCheckable(True)
            item.setChecked(True)
            item.toggled.connect(self.w.render)
            self.checks.append(item)

    def color(self,k):
        if k>=4:
            from PySide6.QtGui import QColor
            return QColor.fromHsv((k*137+121)%360,185,235 if self.w.dark else 167).name()
        return (['#56baff','#ffad64','#48d6a3','#cb9cff'] if self.w.dark else COLORS)[k]

    def clear_dips(self):
        for item in self.checks:
            item.blockSignals(True)
            item.setChecked(False)
            item.blockSignals(False)
        self.w.render()

    def all_dips(self):
        for item in self.checks:
            item.blockSignals(True)
            item.setChecked(True)
            item.blockSignals(False)
        self.w.render()

    def details(self):
        self.w.stop()
        QMessageBox.information(self.w,self.title,self.info.toolTip())

    def edit_inputs(self):
        w=self.w
        w.stop()
        if w.sim:
            return
        key=w.temp_key()
        names=[r[0] for r in w.seq]
        dlg=QDialog(w)
        dlg.setWindowTitle('拟合工况 · 当前批次')
        dlg.resize(630,min(520,w.height()-45))
        layout=QVBoxLayout(dlg)
        layout.addWidget(QLabel('填写独立记录的实际 RH (%) 和温度 (°C)，恒定量也请填写。未知帧留空。'))
        layout.addWidget(QLabel('仅本次会话有效。导出 CSV 可保存工况，应用不修改标定或温度补偿表。'))
        grid=table(HEAD)
        layout.addWidget(grid)
        def populate(values):
            fill(grid,[(name,*values.get(name,('',''))) for name in names],(1,2))
        populate(self.inputs.get(key,{}))
        def rows():
            return [[grid.item(i,j).text() for j in range(3)] for i in range(len(names))]
        def run(mode):
            try:
                if mode=='导入':
                    path,_=QFileDialog.getOpenFileName(dlg,'按文件名导入并替换表格','','CSV (*.csv)')
                    if path:
                        populate(conditions(parse_table(path,HEAD),names))
                elif mode=='导出':
                    path,_=QFileDialog.getSaveFileName(dlg,'另存新工况表','拟合工况.csv','CSV (*.csv)')
                    if path:
                        export_rows(path,[HEAD,*rows()])
                else:
                    self.inputs[key]=conditions(rows(),names)
                    dlg.accept()
            except (ValueError,OSError) as exc:
                warning(dlg,exc)
        line(layout,action('导入 CSV',lambda:run('导入')),action('导出 CSV',lambda:run('导出')),
             None,action('取消',dlg.reject),action('应用',lambda:run('应用'),True))
        if dlg.exec():
            w.render()

    def export_fits(self):
        self.w.stop()
        if not self.fit_rows:
            return warning(self.w,ValueError('没有可导出的拟合结果'))
        path,_=QFileDialog.getSaveFileName(self.w,'拟合参数','拟合参数.csv','CSV (*.csv)')
        if path:
            try:
                export_rows(path,self.fit_rows)
            except (ValueError,OSError) as exc:
                warning(self.w,exc)

    def draw(self,i):
        w=self.w
        p=w.trend
        p.clear()
        self.lines=[]
        mode=self.metric.currentIndex()
        fit=mode in (7,8)
        self.fit_rows=[]
        self.response.setVisible(fit)
        metric=self.yaxis.actions().index(self.yaxis.checkedAction())
        unit_y=['pm','nm','dB'][metric]
        symbol=['Δλ','λ','C'][metric]
        residual=self.errors.isChecked()
        self.response.setText(symbol+('差' if residual else ''))
        for item in self.order.actions():
            item.setVisible(not fit)
        self.choose.setVisible(mode in (1,2,3,7,8))
        self.edit.setVisible(fit and not w.sim)
        self.title=('模拟设定 · ' if w.sim else '实验 · ')+self.metric.currentText()
        self.info.setText('')
        self.info.setToolTip('')
        self.info.setEnabled(False)
        self.info.setCursor(Qt.PointingHandCursor)
        w.plots.setStretch(2,3 if fit else 5)
        w.plots.setStretch(3,5 if fit else 3)
        p.setLabel('bottom','模拟时间 (s)' if w.sim else '序号')
        p.setLabel('left','')
        def message(text):
            p.clear()
            self.lines=[]
            self.info.clear()
            marker=pg.TextItem(text,color=w.accent,anchor=(.5,.5))
            p.addItem(marker)
            marker.setPos(.5,.5)
            p.setRange(xRange=(0,1),yRange=(0,1),padding=0)
        def info(short,long):
            self.info.setEnabled(True)
            self.info.setText('<a href="details" style="text-decoration:none;color:'+w.accent+'">'+short+'</a>')
            self.info.setToolTip(long+'\n点击查看详情')
        if not mode:
            return message('请选择分析指标')
        seq=w.seq
        rows=seq[:i+1]
        ids=np.arange(i+1)*w.sim_config['period']/1000 if w.sim else np.array(w.indices[:i+1])+1
        selected=[k for k,c in enumerate(self.checks) if c.isChecked()]
        prefix=self.prefix
        colors=[self.color(k) for k in range(max(4,len(self.checks)))]
        def ink(k):
            return COLORS[k] if k<4 else self.color(k)
        def legend(dips):
            return ' &nbsp;'.join(f'<span style="color:{colors[k]}">{"● " if j==0 else ""}{prefix}{k+1}</span>' for j,k in enumerate(dips))
        def series(k,label,values,focused=False):
            y=np.asarray(values,dtype=float)
            if not np.isfinite(y).any():
                return
            item=p.plot(ids,y,pen=pg.mkPen(colors[k],width=2.6 if focused else 1.5),
                   symbol='o',symbolSize=5,symbolBrush=colors[k],connect='finite')
            item.setZValue(2 if focused else 1)
            self.lines.append((label,ids,y,ink(k),True))
        if mode in (1,2,3,7,8):
            n=w.tracks.count if w.tracks else max(len(r[3]) for r in seq)
            for k,item in enumerate(self.checks):
                item.setEnabled(k<n)
            if not n:
                return message('已选仅回放 · 可切换全谱寻谷' if not w.profile.currentIndex() and not w.sim else '整批未检出 · 请检查波段及参数')
            dips=[k for k in selected if k<n]
            if not dips:
                return message('请勾选可用的谷位')
            if fit:
                axis=mode-7
                unit=['%RH','°C'][axis]
                p.setLabel('bottom',('模拟 Δ' if w.sim else '')+['湿度 (%RH)','温度 (°C)'][axis])
                p.setLabel('left',('残差' if residual else '校正 '+symbol)+f' ({unit_y})')
                known={} if w.sim else self.inputs.get(w.temp_key(),{})
                if not w.sim and not known:
                    return message('点击“工况”填写独立温湿度记录')
                try:
                    if w.tracks:
                        results=fit_tracks(w.tracks,known,axis,metric)
                    else:
                        samples=seq
                        if metric==2:
                            samples=[(*r[:3],[w.inspector.marker(j,k,v) for k,v in enumerate(r[3])],*r[4:])
                                     for j,r in enumerate(seq)]
                        results=fit_batch(samples,known,axis,w.sim,metric)
                except ValueError as exc:
                    return message(str(exc))
                results=[f for f in results if f.dip in dips]
                if not results:
                    return message('所选轨迹缺少独立工况或一致定位帧')
                best=results[0]
                digits=5 if metric==1 else 2 if metric==0 else 4
                first_r2='—' if best.r2 is None else f'{best.r2:.4f}'
                self.title+=f' · {prefix}{best.dip+1}   {symbol} = {best.slope:+.{digits}f} x {best.intercept:+.9g}    R² {first_r2}    RMSE {best.rms:.3g} {unit_y}'
                if residual:
                    self.title+=' · 残差'
                details=[f'斜率单位 {unit_y}/{unit}，按绝对值排序，截距与 RMSE 单位 {unit_y}。',
                         ('波移以均值为零。' if not metric else '')+'另一变量按均值校正，R² 按校正散点计算。']
                self.fit_rows=[['来源','自变量','响应量','轨迹','样本数','斜率','斜率单位','截距','R²','RMSE','响应单位']]
                for f in results:
                    k=f.dip
                    r2='—' if f.r2 is None else f'{f.r2:.5f}'
                    details.append(f'{prefix}{k+1}   N={len(f.x)}   y={f.slope:+.6g} x {f.intercept:+.9g}   R²={r2}   RMSE={f.rms:.4g}')
                    self.fit_rows.append([w.scope(),unit,symbol,f'{prefix}{k+1}',len(f.x),f.slope,
                                          unit_y+'/'+unit,f.intercept,f.r2,f.rms,unit_y])
                    x=np.array([min(f.x),max(f.x)])
                    y=f.slope*x+f.intercept
                    scatter=f.y
                    if residual:
                        scatter=f.y-(f.slope*f.x+f.intercept)
                        y=np.zeros_like(x)
                    self.lines.append((f'{prefix}{k+1} {f.slope:+.{digits}f}',x,y,ink(k),{'samples':(f.x,scatter)}))
                for f,(_,x,y,_,dots) in reversed(list(zip(results,self.lines))):
                    color=colors[f.dip]
                    p.plot(*dots['samples'],pen=None,symbol='o',symbolSize=6,symbolBrush=color,symbolPen=None)
                    p.plot(x,y,pen=pg.mkPen(color,width=3 if f is best else 1.3))
                keys=[f.dip for f in results]
                if w.width()<1100:
                    summary=f'{prefix}{best.dip+1} 详情'
                else:
                    summary=legend(keys[:3])+f' &nbsp; {best.slope:+.{digits}f} {unit_y}/{unit}'
                info(summary,'\n'.join(details))
                p.autoRange(padding=.1)
                return
            if w.tracks:
                axis=int(self.order.actions()[1].isChecked())
                known=self.inputs.get(w.temp_key(),{})
                fitted=fit_tracks(w.tracks,known,axis) if known else []
                slopes={f.dip:f.slope for f in fitted}
                dips.sort(key=lambda k:-abs(slopes[k]) if k in slopes else 1)
                unit=['%RH','°C'][axis]
                details=['按独立工况拟合灵敏度排序，未拟合轨迹按编号排列。']
                p.setLabel('left',['','Δλ (nm)','λ (nm)','C (dB)'][mode])
                for k in dips:
                    fs=w.tracks.frames
                    base=w.ref if w.ref is not None else next(j for j,f in enumerate(fs) if k in f)
                    def point(f):
                        if k not in f or (mode==1 and k not in fs[base]):
                            return np.nan
                        if mode==3:
                            return f[k].db
                        return f[k].nm-(fs[base][k].nm if mode==1 else 0)
                    series(k,f'P{k+1}',[point(f) for f in fs[:i+1]],k==dips[0] and k in slopes)
                    detail=f'P{k+1}  '+(f'{slopes[k]:+.2f} pm/{unit}' if k in slopes else '未拟合')
                    if mode==1:
                        detail+='   参考 '+seq[base][0]+(' 缺谷' if k not in fs[base] else '')
                    details.append(detail)
                if not self.lines:
                    return message('当前范围或参考帧缺少所选谷位')
                info(legend(dips[:4])+(f' +{len(dips)-4}' if len(dips)>4 else ''),'\n'.join(details))
                p.setXRange(1,max(2,w.indices[-1]+1),padding=.02)
                p.enableAutoRange('y')
                return
            coeff=w.k if not w.sim and w.k is not None else COEFF[4:] if n==1 else COEFF[:4]
            axis=int(self.order.actions()[1].isChecked())
            source='模型' if w.sim else w.cal_label()
            known={} if w.sim else self.inputs.get(w.temp_key(),{})
            if known:
                try:
                    fitted=fit_batch(seq,known,axis)
                except ValueError:
                    pass
                else:
                    coeff=coeff.copy()
                    for f in fitted:
                        coeff[f.dip,axis]=f.slope
                    source='独立工况拟合'
            dips=rank(dips,coeff,axis)
            base=w.ref if w.ref is not None else next(j for j,r in enumerate(seq) if len(r[3]))
            p.setLabel('left',['','Δλ (nm)','λ (nm)','C (dB)'][mode])
            def value(j,r,k):
                if k>=len(r[3]):
                    return np.nan
                z=r[3][k]
                if mode==3:
                    return w.inspector.marker(j,k,z)
                return z-seq[base][3][k] if mode==1 else z
            for k in dips:
                series(k,f'{prefix}{k+1}',[value(j,r,k) for j,r in enumerate(rows)],k==dips[0])
            unit=['%RH','°C'][axis]
            details=[source+' · 按'+['湿度','温度'][axis]+'灵敏度绝对值排序']
            if mode==1:
                details.append('参考帧 '+seq[base][0])
                self.title+=' · 参考 '+seq[base][0]
            for k in dips:
                label=f'{prefix}{k+1}'
                label+=f'  {coeff[k,axis]:+.2f} pm/{unit}'
                details.append(label)
            info(legend(dips),'\n'.join(details))
        elif mode==4:
            p.setLabel('left','C (dB)')
            series(0,'全谱最低值',[np.min(r[2][0]) for r in rows])
        else:
            if mode==6 and w.sim:
                return message('模拟设定无回代残差')
            if not w.sim and (w.ref is None or not w.algorithm.currentIndex()):
                return message('请设置参考帧并选择解算方法')
            vals=[]
            for j,row in enumerate(rows):
                if w.sim:
                    vals.append(row[5:7])
                else:
                    diag=[]
                    result=w.estimate(j,diag)[0]
                    vals.append((diag[0].rms if diag else np.nan,) if mode==6 else
                                (result.rh,result.temp) if result else (np.nan,np.nan))
            if mode==6:
                p.setLabel('left','RMS (pm)')
                series(0,'回代 RMS',[r[0] for r in vals])
            else:
                p.setLabel('left','变化量')
                for k,label in enumerate(['ΔRH (%RH)','ΔT (°C)']):
                    series(k,label,[r[k] for r in vals])
                info('ΔRH / ΔT','蓝色 ΔRH (%RH) · 橙色 ΔT (°C)')
        if not self.lines:
            return message('截至当前帧无可用读数')
        p.setXRange(0 if w.sim else 1,max(.1,(len(seq)-1)*w.sim_config['period']/1000) if w.sim else max(2,w.indices[-1]+1),padding=.02)
        p.enableAutoRange('y')
