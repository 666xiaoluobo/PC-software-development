"""Local provenance for a file in its batch, keyed by name and content digest."""
from datetime import date
import sqlite3
from PySide6.QtWidgets import (QWidget,QLabel,QVBoxLayout,QLineEdit,QFileDialog,
                               QHeaderView,QDialog,QFormLayout)
from PySide6.QtCore import Qt
from editors import action,line,table,fill,warning
from monitoring import combo
from records import export_rows,parse_table
from analysis_core import guess,PROFILES

HEAD=['批次','文件','SHA256','样品','工况','实验日期','标定适用性','依据']
STATES=['待核实','已核实适用','不适用']


def validate(row):
    sample,condition,day,status,source=row
    if day:
        try:
            if date.fromisoformat(day).isoformat()!=day:
                raise ValueError()
        except ValueError:
            raise ValueError('实验日期请填写 YYYY-MM-DD，未知时留空')
    if status not in STATES or (status!='待核实' and (not source.strip() or source.startswith('目录线索'))):
        raise ValueError('请选择标定适用性，已判定时需填写依据')
    if status=='已核实适用' and not (sample.strip() and condition.strip()):
        raise ValueError('请先核对样品和工况')
    if any(len(v)>200 for v in row):
        raise ValueError('单项最多 200 字')


def hints(batch):
    folder=batch.split('/')[-1]
    if batch.startswith('MI湿度/'):
        return 'MI · '+next((part for part in batch.split('/') if 'sio2' in part.lower()),'膜层待核实'),folder
    if '明胶长周期温湿度/湿度/' in batch:
        sample={'0.08':'S1','0.10':'S2','0.15':'S3'}.get(folder[:4],'待核实')
        return 'LPFG · '+sample+(' 加厚' if '加厚' in folder else ''),'湿度'
    if batch.startswith('长周期/'):
        return 'LPFG','温度' if '温度25C' in folder else ''
    return '',''


class Register:
    def __init__(self,db):
        self.db=db
        db.execute("""CREATE TABLE IF NOT EXISTS catalog(
            batch TEXT, file TEXT, digest TEXT, sample TEXT, condition TEXT,
            day TEXT, applicability TEXT, evidence TEXT, PRIMARY KEY(batch,file,digest))""")
        self.items={}
        self.values={}

    def load(self,data):
        self.items={(g,r.path.name,r.digest):r for g,seq in data.items() for r in seq}
        self.values={row[:3]:row[3:] for row in self.db.execute('SELECT * FROM catalog') if row[:3] in self.items}

    def get(self,key):
        sample,condition=hints(key[0])
        return self.values.get(key,(sample,condition,'','待核实','目录线索，未核实具体工况' if sample else ''))

    def update(self,rows):
        pending={}
        for row in rows:
            key=tuple(row[:3])
            if key not in self.items or key in pending:
                raise ValueError('批次、文件或哈希不匹配，或重复行：'+row[1])
            validate(row[3:])
            pending[key]=tuple(row[3:])
        with self.db:
            self.db.executemany('INSERT OR REPLACE INTO catalog VALUES(?,?,?,?,?,?,?,?)',
                                [k+v for k,v in pending.items()])
        self.values.update(pending)

    def export(self,path):
        export_rows(path,[HEAD]+[k+self.get(k) for k in self.items])


class Catalog(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w
        self.reg=w.register
        self.setObjectName('card')
        box=QVBoxLayout(self)
        self.info=QLabel()
        self.info.setObjectName('heading')
        box.addWidget(self.info)
        self.search=QLineEdit()
        self.search.setPlaceholderText('检索目录、文件、样品、工况、日期、哈希')
        self.state=combo(['全部状态',*STATES],'全部状态')
        line(box,self.search,self.state,action('导入台账',self.load_csv),action('导出全部',self.save_csv),action('全库复核',self.review))
        self.grid=table(['相对目录','文件','点数','定位模板','样品','工况','实验日期','标定适用性'])
        for i in (1,2,3,6,7):
            self.grid.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeToContents)
        box.addWidget(self.grid)
        self.hint=QLabel()
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.PlainText)
        box.addWidget(self.hint)
        line(box,'目录仅供定位，未知信息留空。',None,action('编辑选中',self.edit),action('打开回放',self.open,True))
        self.state.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        self.grid.cellDoubleClicked.connect(lambda *_:self.open())
        self.grid.currentCellChanged.connect(self.selected)

    def refresh(self,*_):
        rows=[]
        self.keys=[]
        term=self.search.text().strip().lower()
        for key,r in self.reg.items.items():
            values=self.reg.get(key)
            if self.state.currentIndex() and self.state.currentText()!=values[3]:
                continue
            if term not in ' '.join(key+values).lower():
                continue
            self.keys.append(key)
            rows.append([*key[:2],len(r.x),list(PROFILES)[guess(r.path.parent.as_posix())],*values[:4]])
        self.grid.blockSignals(True)
        fill(self.grid,rows)
        self.grid.setCurrentCell(0 if rows else -1,0)
        self.grid.blockSignals(False)
        self.selected()
        count=sum(self.reg.get(k)[3]=='待核实' for k in self.reg.items)
        self.info.setText(f'实验台账    /    {len(self.w.data)} 批    ·    {len(self.reg.items)} 份    ·    {count} 份待核实    ·    当前筛选 {len(rows)} 份')

    def current(self):
        i=self.grid.currentRow()
        return self.keys[i] if 0<=i<len(self.keys) else None

    def selected(self,*_):
        k=self.current()
        self.hint.setText('依据：'+(self.reg.get(k)[4] or '待补')+'    /    '+(self.reg.items[k].error or '网格递增') if k else '无匹配记录')

    def open(self):
        k=self.current()
        if k:
            w=self.w
            w.mode(False)
            w.group.setCurrentIndex(w.group.findData(k[0]))
            w.nav.setCurrentRow(1)
            w.files.setCurrentRow(next(i for i,f in enumerate(w.seq) if f[0]==k[1]))

    def edit(self):
        k=self.current()
        if not k:
            return
        dlg=QDialog(self)
        dlg.setWindowTitle('核对实验记录 · '+k[1])
        dlg.resize(490,300)
        layout=QVBoxLayout(dlg)
        form=QFormLayout()
        layout.addLayout(form)
        fields=[]
        for i,(name,val) in enumerate(zip(HEAD[3:],self.reg.get(k))):
            field=combo(STATES,val) if i==3 else QLineEdit(val)
            fields.append(field)
            form.addRow(name,field)
        fields[2].setPlaceholderText('YYYY-MM-DD')
        def save():
            vals=tuple(v.currentText() if i==3 else v.text().strip() for i,v in enumerate(fields))
            try:
                self.reg.update([k+vals])
                dlg.accept()
            except (ValueError,sqlite3.Error) as e:
                warning(dlg,e)
        line(layout,None,action('取消',dlg.reject),action('保存',save,True))
        if dlg.exec():
            self.refresh()
            self.w.render()

    def review(self):
        from review import review
        from PySide6.QtWidgets import QApplication,QMessageBox
        if not self.w.data:
            warning(self,ValueError('请先加载光谱目录'))
            return
        manifest,_=QFileDialog.getOpenFileName(self,'可选对照清单 · 取消则仅分析已加载光谱','manifest.csv','CSV (*.csv)')
        path,_=QFileDialog.getSaveFileName(self,'全部批次 · 使用默认模板和名义系数','全库复核.zip','ZIP (*.zip)')
        if not path:
            return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                summary=review(self.w.data,path,manifest)
            finally:
                QApplication.restoreOverrideCursor()
            QMessageBox.information(self,'已导出全库复核',summary+'\n模拟检出率仅用于算法评估，未更改门限。')
        except Exception as exc:
            warning(self,exc)

    def save_csv(self):
        path,_=QFileDialog.getSaveFileName(self,'导出全部光谱台账','catalog.csv','CSV (*.csv)')
        if path:
            try:
                self.reg.export(path)
            except OSError as e:
                warning(self,e)

    def load_csv(self):
        from PySide6.QtWidgets import QMessageBox
        path,_=QFileDialog.getOpenFileName(self,'选择已核对的台账','','CSV (*.csv)')
        if path:
            try:
                rows=parse_table(path,HEAD)
                if QMessageBox.question(self,'更新台账',f'将更新 {len(rows)} 条元数据，空白字段会清除对应旧值。继续？',
                                        QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                    self.reg.update(rows)
                    self.refresh()
                    self.w.render()
            except (ValueError,OSError,sqlite3.Error) as e:
                warning(self,e)
