from html import escape
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QComboBox,QPushButton,QMenu,QFileDialog,QLabel,QMessageBox,QSizePolicy
from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup
from dipfit import response_tracks
from editors import action,warning
from figures import COLORS
from records import export_rows
import variables

METRICS=['选择分析指标','波长变化','特征波长','特征强度','全谱极值','强度变化','半高宽','线性拟合','显著度','补偿湿度变化']
RESPONSES=['波长变化','特征波长','特征强度','强度变化','半高宽','显著度']


class Trends:
    def __init__(self,w,heading):
        self.w=w
        self.metric=QComboBox()
        self.metric.addItems(METRICS)
        self.metric.setToolTip('手动选择趋势指标，拟合使用整批，其余显示至当前帧')
        heading.addWidget(self.metric)
        self.choose=QPushButton('特征')
        self.choose.setToolTip('勾选要显示的特征，点击图例查看详情')
        self.menu=QMenu(self.choose)
        self.choose.setMenu(self.menu)
        heading.addWidget(self.choose)
        self.checks=[]
        self.divider=self.menu.addSeparator()
        self.menu.addAction('全部特征',self.all_dips)
        self.menu.addAction('清空勾选',self.clear_dips)
        self.menu.addSeparator()
        self.response=QPushButton('Δλ')
        response_menu=QMenu(self.response)
        self.response.setMenu(response_menu)
        self.yaxis=QActionGroup(response_menu)
        for label in RESPONSES:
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
        self.edit=action('实验变量',lambda:variables.edit(w))
        w.methods.insertWidget(2,self.edit)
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
        QMessageBox.information(self.w,self.title,self.info.toolTip())

    def export_fits(self):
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
        fit=mode==7
        self.fit_rows=[]
        self.response.setVisible(fit)
        metric=self.yaxis.actions().index(self.yaxis.checkedAction())
        u=w.signal_unit()
        delta_unit='dB' if u=='dBm' else u
        units=['pm','nm',u,delta_unit,'nm',delta_unit]
        symbols=['Δλ','λ','I','ΔI','宽度','显著度']
        unit_y=units[metric]
        symbol=symbols[metric]
        residual=self.errors.isChecked()
        self.response.setText(symbol+('差' if residual else ''))
        self.choose.setVisible(mode not in (0,4,9))
        self.edit.setVisible(w.tracks is not None)
        self.title=w.signal_name()+' · '+(w.polarity.currentText()+' · ' if w.tracks else '')+self.metric.currentText()
        self.info.setText('')
        self.info.setToolTip('')
        self.info.setEnabled(False)
        self.info.setCursor(Qt.PointingHandCursor)
        w.plots.setStretch(2,3 if fit else 5)
        w.plots.setStretch(3,5 if fit else 3)
        p.setLabel('bottom','序号')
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
        ids=np.array(w.indices[:i+1])+1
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
        if mode in (1,2,3,5,6,7,8):
            n=w.tracks.count if w.tracks else max(len(r[3]) for r in seq)
            for k,item in enumerate(self.checks):
                item.setEnabled(k<n)
            if not n:
                return message('已选仅看原谱 · 可切换通用分析' if not w.profile.currentIndex() else '整批未检出 · 请检查波段及参数')
            dips=[k for k in selected if k<n]
            if not dips:
                return message('请勾选可用的特征')
            if fit:
                if not w.tracks:
                    return message('请选择通用分析进行拟合')
                label,unit,known=w.variable()
                p.setLabel('bottom',escape(label+' ('+unit+')') if label else '实验变量')
                p.setLabel('left',('残差' if residual else symbol)+f' ({unit_y})')
                if not known:
                    return message('点击“实验变量”填写物理量名称、单位和数值')
                results=response_tracks(w.tracks,known,metric)
                results=[f for f in results if f.dip in dips]
                if not results:
                    return message('每条特征至少需要 3 个不同变量值及一致定位')
                best=results[0]
                digits=6
                first_r2='—' if best.r2 is None else f'{best.r2:.4f}'
                self.title+=f' · {label} · {prefix}{best.dip+1}   {symbol} = {best.slope:+.{digits}g} x {best.intercept:+.9g}    R² {first_r2}    RMSE {best.rms:.3g} {unit_y}'
                if residual:
                    self.title+=' · 残差'
                details=[f'斜率单位 {unit_y}/{unit}，按绝对值排序，截距与 RMSE 单位 {unit_y}。',
                         ('变化量以有效样本均值为零。' if metric in (0,3) else '')+'请比较相同样本范围的斜率。']
                if any(not np.array_equal(f.x,best.x) for f in results):
                    details.insert(0,'各轨迹有效工况不同，斜率排序仅供查看。')
                self.fit_rows=[['来源','自变量','响应量','轨迹','样本数','斜率','斜率单位','截距','R²','RMSE','响应单位']]
                for f in results:
                    k=f.dip
                    r2='—' if f.r2 is None else f'{f.r2:.5f}'
                    details.append(f'{prefix}{k+1}   N={len(f.x)}   y={f.slope:+.6g} x {f.intercept:+.9g}   R²={r2}   RMSE={f.rms:.4g}')
                    self.fit_rows.append([w.scope(),label+' ('+unit+')',symbol,f'{prefix}{k+1}',len(f.x),f.slope,
                                          unit_y+'/'+unit,f.intercept,f.r2,f.rms,unit_y])
                    x=np.array([min(f.x),max(f.x)])
                    y=f.slope*x+f.intercept
                    scatter=f.y
                    if residual:
                        scatter=f.y-(f.slope*f.x+f.intercept)
                        y=np.zeros_like(x)
                    key=f'{prefix}{k+1}'
                    if len(results)<=4:
                        key+=f' {f.slope:+.{digits}g}'
                    self.lines.append((key,x,y,ink(k),{'samples':(f.x,scatter)}))
                for f,(_,x,y,_,dots) in reversed(list(zip(results,self.lines))):
                    color=colors[f.dip]
                    p.plot(*dots['samples'],pen=None,symbol='o',symbolSize=6,symbolBrush=color,symbolPen=None)
                    p.plot(x,y,pen=pg.mkPen(color,width=3 if f is best else 1.3))
                keys=[f.dip for f in results]
                if w.width()<1100:
                    summary=f'{prefix}{best.dip+1} 详情'
                else:
                    summary=legend(keys[:3])+f' &nbsp; {best.slope:+.{digits}g} {unit_y}/{escape(unit)}'
                info(summary,'\n'.join(details))
                p.autoRange(padding=.1)
                return
            response={1:0,2:1,3:2,5:3,6:4,8:5}[mode]
            p.setLabel('left',symbols[response]+' ('+('nm' if mode==1 else units[response])+')')
            displayed=[]
            for k in dips:
                def value(j):
                    if w.tracks:
                        d=w.tracks.frames[j].get(k)
                        if d is None or (response>=4 and d.manual):
                            return np.nan
                        return (d.nm,d.nm,d.db,d.db,d.width,d.prominence)[response]
                    if k>=len(seq[j][3]) or response>=4:
                        return np.nan
                    v=seq[j][3][k]
                    return v if response<2 else w.inspector.marker(j,k,v)
                y=np.array([value(j) for j in range(i+1)])
                if mode in (1,5) and np.isfinite(y).any():
                    y-=value(w.ref) if w.ref is not None else y[np.isfinite(y)][0]
                if np.isfinite(y).any():
                    series(k,f'{prefix}{k+1}',y)
                    displayed.append(k)
            if not displayed:
                return message('当前范围没有可用特征，请核对参考帧或参数')
            info(legend(displayed[:4]),' · '.join(f'{prefix}{k+1}' for k in displayed))
        elif mode==4:
            peak=w.tracks and w.tracks.peak
            p.setLabel('left',('最大值' if peak else '最小值')+f' ({u})')
            series(0,'全谱最大值' if peak else '全谱最小值',
                   [(np.max if peak else np.min)(row[2][0]) for row in rows])
        else:
            p.setLabel('left','ΔRH (%RH)')
            values=[w.estimate(j)[0] for j in range(i+1)]
            series(0,'补偿湿度变化',[v.rh if v else np.nan for v in values])
            if not self.lines:
                return message('请选择温差补偿并设置参考帧')
        p.setXRange(1,max(2,w.indices[-1]+1),padding=.02)
        p.enableAutoRange('y')
