"""Manual capture and one-based batch selection."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import csv
import os
import re


def next_number(folder):
    return 1+max((int(p.stem) for p in Path(folder).iterdir()
                  if p.suffix.lower()=='.csv' and re.fullmatch(r'[0-9]+',p.stem)),default=0)


def save_frame(folder,frame,real):
    """Publish only complete CSVs, with no replacement even during concurrent saves."""
    folder=Path(folder)
    with NamedTemporaryFile(dir=folder,delete=False,suffix='.part') as temp:
        path=Path(temp.name)
    try:
        with path.open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.writer(stream)
            writer.writerow(['Wavelength' if real else 'MOCK_Wavelength','Power1','Power2','Power3'])
            writer.writerows(frame)
            stream.flush()
            os.fsync(stream.fileno())
        number=next_number(folder)
        while True:
            dest=folder/f'{number}.csv'
            try:
                if os.name=='nt':
                    path.rename(dest)
                else:
                    os.link(path,dest)
                return dest
            except FileExistsError:
                number+=1
    finally:
        path.unlink(missing_ok=True)


def parse_frames(text,count):
    chosen=set()
    for token in text.replace('，',',').split(','):
        token=token.strip()
        if re.fullmatch(r'[0-9]+',token):
            a=b=int(token)
            step=1
        elif re.fullmatch(r'[0-9]+-[0-9]+',token):
            a,b=map(int,token.split('-'))
            step=1
        elif re.fullmatch(r'[0-9]+:[0-9]+:[0-9]+',token):
            a,step,b=map(int,token.split(':'))
        else:
            raise ValueError('请输入帧号、范围或起点:步长:终点')
        if not 1<=a<=b<=count or step<1:
            raise ValueError(f'帧号须在 1～{count} 内，升序，步长至少为 1')
        chosen.update(range(a-1,b,step))
    return sorted(chosen)


def choose(w):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QLineEdit,QListWidget,QListWidgetItem,QLabel
    from PySide6.QtCore import Qt
    from editors import action,line
    if w.sim or w.worker and w.worker.isRunning():
        return
    w.stop()
    batch=w.data[w.group.currentData()]
    current=w.indices[w.files.currentRow()]
    dlg=QDialog(w)
    dlg.setWindowTitle('选帧 · 按原批次顺序分析')
    dlg.resize(490,min(490,w.height()-45))
    layout=QVBoxLayout(dlg)
    field=QLineEdit()
    field.setPlaceholderText('原批次序号，例如 1,3,5-8 或 1:2:9')
    layout.addWidget(field)
    listing=QListWidget()
    layout.addWidget(listing)
    for i,s in enumerate(batch):
        item=QListWidgetItem(f'  #{i+1}     {s.path.name}   {s.error}',listing)
        item.setToolTip(str(s.path))
        item.setCheckState(Qt.Unchecked)
    note=QLabel()
    layout.addWidget(note)
    layout.addWidget(QLabel('按所选帧重新跟踪，请复核谷号、映射和参考帧。'))
    def checked():
        return [i for i in range(len(batch)) if listing.item(i).checkState()==Qt.Checked]
    def update(*_):
        field.clear()
        note.setText(f'已选 {len(checked())} / {len(batch)} 帧')
    def mark(values,keep=False):
        selected=set(values)
        listing.blockSignals(True)
        for i in range(len(batch)):
            listing.item(i).setCheckState(Qt.Checked if i in selected else Qt.Unchecked)
        listing.blockSignals(False)
        if not keep:
            update()
    def typed(text):
        try:
            ids=parse_frames(text,len(batch))
            mark(ids,True)
            note.setText(f'已选 {len(ids)} / {len(batch)} 帧')
        except ValueError as exc:
            note.setText(str(exc))
    def apply():
        try:
            ids=parse_frames(field.text(),len(batch)) if field.text() else checked()
        except ValueError as exc:
            note.setText(str(exc))
            return
        if not ids:
            note.setText('请至少选择一帧')
            return
        dlg.accept()
    listing.itemChanged.connect(update)
    field.textEdited.connect(typed)
    line(layout,action('全选',lambda:mark(range(len(batch)))),action('当前帧',lambda:mark([current])),
         action('清空',lambda:mark([])),None,action('取消',dlg.reject),action('应用',apply,True))
    field.returnPressed.connect(apply)
    from PySide6.QtWidgets import QPushButton
    for button in dlg.findChildren(QPushButton):
        button.setAutoDefault(False)
    mark(w.indices)
    if dlg.exec() and checked()!=w.indices:
        w.select_frames(checked(),current)
