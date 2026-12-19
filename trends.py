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
        for i in range(4):
            item=self.menu.addAction(f'D{i+1}')
            item.setCheckable(True)
            item.setChecked(True)
            item.toggled.connect(w.render)
            self.checks.append(item)
        self.menu.addSeparator()
        self.menu.addAction('全部谷位',self.all_dips)
        self.menu.addSeparator()
        self.order=QActionGroup(self.menu)
        for label in ('按湿度灵敏度排序','按温度灵敏度排序'):
            item=self.menu.addAction(label)
            item.setCheckable(True)
            self.order.addAction(item)
        self.order.actions()[0].setChecked(True)
        self.order.triggered.connect(lambda *_:w.render())
        self.edit=action('工况',self.edit_inputs)
        heading.addWidget(self.edit)
        self.info=QLabel()
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.info.setAlignment(Qt.AlignCenter)
        self.info.setStyleSheet("font-size:12px;font-weight:bold;")
        self.info.linkActivated.connect(lambda _:self.details())
        heading.addWidget(self.info,1)
        self.metric.currentIndexChanged.connect(w.render)

    def color(self,k):
        return (['#56baff','#ffad64','#48d6a3','#cb9cff'] if self.w.dark else COLORS)[k]

    def all_dips(self):
        for item in self.checks:
            item.setChecked(True)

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

    def draw(self,i):
        w=self.w
        p=w.trend
        p.clear()
        self.lines=[]
        mode=self.metric.currentIndex()
        fit=mode in (7,8)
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
        ids=np.arange(i+1)*w.sim_config['period']/1000 if w.sim else np.arange(1,i+2)
        selected=[k for k,c in enumerate(self.checks) if c.isChecked()]
        colors=[self.color(k) for k in range(4)]
        def legend(dips):
            return ' &nbsp;'.join(f'<span style="color:{colors[k]}">{"● " if j==0 else ""}D{k+1}</span>' for j,k in enumerate(dips))
        def series(k,label,values,focused=False):
            y=np.asarray(values,dtype=float)
            if not np.isfinite(y).any():
                return
            item=p.plot(ids,y,pen=pg.mkPen(colors[k],width=2.6 if focused else 1.5),
                   symbol='o',symbolSize=5,symbolBrush=colors[k],connect='finite')
            item.setZValue(2 if focused else 1)
            self.lines.append((label,ids,y,COLORS[k],True))
        if mode in (1,2,3,7,8):
            n=max(len(r[3]) for r in seq)
            for k,item in enumerate(self.checks):
                item.setEnabled(k<n)
            if not n:
                return message('当前模板未定位到谷位')
            dips=[k for k in selected if k<n]
            if not dips:
                return message('请勾选可用的谷位')
            if fit:
                axis=mode-7
                unit=['%RH','°C'][axis]
                p.setLabel('bottom',('模拟 Δ' if w.sim else '')+['湿度 (%RH)','温度 (°C)'][axis])
                p.setLabel('left','校正 Δλ (pm)')
                known={} if w.sim else self.inputs.get(w.temp_key(),{})
                if not w.sim and not known:
                    return message('点击“工况”填写独立温湿度记录')
                try:
                    results=fit_batch(seq,known,axis,w.sim)
                except ValueError as exc:
                    return message(str(exc))
                results=[f for f in results if f.dip in dips]
                best=results[0]
                self.title+=f' · D{best.dip+1}  {best.slope:+.2f} pm/{unit}'
                details=[f'整批 {len(best.x)} 帧，按所选谷的灵敏度绝对值排序。单位 pm/{unit}。',
                         '波长相对均值，另一变量按均值校正。R² 为校正后拟合优度。']
                for f in results:
                    k=f.dip
                    r2='—' if f.r2 is None else f'{f.r2:.5f}'
                    details.append(f'D{k+1}   k={f.slope:+.3f}   b={f.intercept:.3f} pm   R²={r2}   RMS={f.rms:.3f} pm')
                    x=np.array([min(f.x),max(f.x)])
                    y=f.slope*x+f.intercept
                    self.lines.append((f'D{k+1} {f.slope:+.2f}',x,y,COLORS[k],{'samples':(f.x,f.y)}))
                for f,(_,x,y,_,_) in reversed(list(zip(results,self.lines))):
                    color=colors[f.dip]
                    p.plot(f.x,f.y,pen=None,symbol='o',symbolSize=6,symbolBrush=color,symbolPen=None)
                    p.plot(x,y,pen=pg.mkPen(color,width=3 if f is best else 1.3))
                keys=[f.dip for f in results]
                if w.width()<1150:
                    summary=f'D{best.dip+1} {best.slope:+.4g} pm/{unit}'
                else:
                    summary=legend(keys)+f' &nbsp; {best.slope:+.2f} pm/{unit}'
                info(summary,'\n'.join(details))
                p.autoRange(padding=.1)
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
                series(k,f'D{k+1}',[value(j,r,k) for j,r in enumerate(rows)],k==dips[0])
            unit=['%RH','°C'][axis]
            details=[source+' · 按'+['湿度','温度'][axis]+'灵敏度绝对值排序']
            if mode==1:
                details.append('参考帧 '+seq[base][0])
                self.title+=' · 参考 '+seq[base][0]
            for k in dips:
                label=f'D{k+1}'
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
        p.setXRange(0 if w.sim else 1,max(.1,(len(seq)-1)*w.sim_config['period']/1000) if w.sim else max(2,len(seq)),padding=.02)
        p.enableAutoRange('y')
