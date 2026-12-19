"""Local-only chapter 6 evidence packages; never bundle raw spectra or databases."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import datetime
from xml.etree import ElementTree
from PySide6.QtWidgets import QFileDialog,QMessageBox
from analysis_core import VERSION
from comparison import HEAD,evaluate
from records import export_rows


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package(target,files,readme):
    contents={'归档说明.md':readme.encode('utf-8')}
    contents.update({name:Path(path).read_bytes() for name,path in files.items()})
    contents['SHA256.txt']=''.join(f'{digest(b)}  {name}\n' for name,b in contents.items()).encode('utf-8')
    with ZipFile(target,'x',compression=ZIP_DEFLATED) as archive:
        for key,data in contents.items():
            archive.writestr(key,data)
    with ZipFile(target) as archive:
        if archive.testzip() or any(digest(archive.read(k))!=digest(v) for k,v in contents.items()):
            raise OSError('归档校验失败')


def release_evidence(out):
    out=Path(out)
    files={}
    for file in out.iterdir():
        if file.suffix in ('.pdf','.png','.csv') or file.name in ('测试记录.md','pytest.xml','全库复核.zip'):
            files['验收/'+file.name]=file
    for scene in ('simulation','local'):
        pdf=out/scene/'test.pdf'
        if pdf.exists():
            files[f'打包验证/{scene}.pdf']=pdf
    rows=[['测试项','结果','用时_s']]
    for test in ElementTree.parse(out/'pytest.xml').findall('.//testcase'):
        rows.append([test.get('name'),'跳过' if test.find('skipped') is not None else '通过',test.get('time')])
    table=out/'测试明细.csv'
    export_rows(table,rows)
    files['验收/测试明细.csv']=table
    package(out/'第六章_系统验收.zip',files,
            f'# 第六章系统验收 · V{VERSION}\n\n范围见测试记录。截图中模拟值、临时标定和测试限值仅供验证。'
            '报告和截图不证明整机精度或实机通信。原谱按哈希在项目外部核对。\n')


def current(w,target):
    from reporting import generate
    with TemporaryDirectory() as temp:
        root=Path(temp)
        f=w.seq[w.files.currentRow()]
        if not w.sim:
            for r in w.data[w.group.currentData()]:
                if digest(r.path.read_bytes())!=r.digest:
                    raise ValueError('磁盘原谱已变化，请重新打开目录')
        generate(w,root/'实验报告.pdf')
        w.save(root/'逐帧快照.csv')
        w.inspector.save(root/'光谱.pdf')
        w.inspector.save(root/'光谱.png')
        if not w.grab().save(str(root/'界面.png')):
            raise OSError('未能保存窗口截图')
        sigma=w.compare.sigma.value()
        rows,reason=evaluate(w,sigma)
        export_rows(root/'算法对比.csv',[['条件','位移标准差_pm',*HEAD]]+[[reason,sigma,*row] for row in rows])
        if not w.sim:
            w.register.export(root/'全库实验台账.csv')
        notes=(f'# 第六章批次材料 · V{VERSION}\n\n{datetime.now().astimezone().isoformat(timespec="seconds")}\n\n'
               f'来源 {w.scope()}，当前帧 {f[0]}。含当前窗口截图、当前视野光谱、整批报告和逐帧快照。'
               '光谱图按所选通道导出，报告使用 C。原谱另存，按快照中的哈希核对。'
               '实验模式附全库台账，含作者录入的元数据，分享前请检查。模拟数据不作实测结论。'
               '各文件校验值见 SHA256.txt。\n')
        package(target,{p.name:p for p in root.iterdir()},notes)


def choose_archive(w):
    w.stop()
    path,_=QFileDialog.getSaveFileName(w,'保存本地材料（实验模式包含全库台账）','第六章_批次材料.zip','ZIP (*.zip)')
    if path:
        try:
            current(w,path if path.lower().endswith('.zip') else path+'.zip')
            w.status.setText('第六章材料已保存并核验 SHA-256')
        except Exception as exc:
            QMessageBox.warning(w,'无法归档',str(exc))
