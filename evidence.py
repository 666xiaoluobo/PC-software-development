"""Local-only chapter 6 evidence packages; never bundle raw spectra or databases."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import datetime
from xml.etree import ElementTree
from analysis_core import VERSION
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
    for scene in ('empty','loaded'):
        check=out/scene/'smoke.txt'
        if check.exists():
            files[f'打包验证/{scene}.txt']=check
    rows=[['测试项','结果','用时_s']]
    for test in ElementTree.parse(out/'pytest.xml').findall('.//testcase'):
        rows.append([test.get('name'),'跳过' if test.find('skipped') is not None else '通过',test.get('time')])
    table=out/'测试明细.csv'
    export_rows(table,rows)
    files['验收/测试明细.csv']=table
    package(out/'第六章_系统验收.zip',files,
            f'# 第六章系统验收 · V{VERSION}\n\n范围见测试记录。截图中工况值、临时标定和测试限值仅供验证。'
            '报告和截图不证明整机精度或实机通信。原谱按哈希在项目外部核对。\n')
