"""Check MSI metadata and administrative image without registering the product."""
import filecmp
import msilib as m
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from pypdf import PdfReader
from build_msi import APP,VERSION,UPGRADE


def verify():
    dist=Path(__file__).resolve().parent/'dist'
    folder=dist/APP
    path=dist/(APP+'-x64.msi')
    db=m.OpenDatabase(str(path),m.MSIDBOPEN_READONLY)
    def column(sql):
        view=db.OpenView(sql)
        view.Execute(None)
        return [row.GetString(1) for row in iter(view.Fetch,None)]
    assert column("SELECT Value FROM Property WHERE Property='ProductVersion'")==[VERSION]
    assert column("SELECT UpgradeCode FROM Upgrade")==[UPGRADE]*2
    assert set(column("SELECT Directory_ FROM Shortcut"))=={'DesktopFolder','ProgramMenuFolder'}
    with TemporaryDirectory(prefix='fiber-msi-') as temp:
        root=Path(temp)
        subprocess.run(['msiexec.exe','/a',str(path),'/qn','TARGETDIR='+temp],check=True,timeout=180)
        target=root/'Programs/FiberMonitor'
        files=[f for f in folder.rglob('*') if f.is_file()]
        assert len(files)==len(column('SELECT File FROM File'))
        for file in files:
            if not filecmp.cmp(file,target/file.relative_to(folder),shallow=False):
                raise ValueError(str(file))
        env=dict(os.environ,FIBER_HOME=str(root/'store'),FIBER_DATA=str(root/'absent'),QT_SCALE_FACTOR='1.5')
        subprocess.run([str(target/(APP+'.exe')),'--smoke-test','--report-test'],
                       env=env,check=True,timeout=60)
        assert len(PdfReader(root/'store/test.pdf').pages)==5
        print(VERSION,len(files),'files verified, 150% smoke test passed')


if __name__=='__main__':
    verify()
