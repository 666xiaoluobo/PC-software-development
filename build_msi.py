"""Create a per-user MSI from the verified x64 folder with Python 3.10."""
import os
from pathlib import Path
import uuid
import msilib as m
from msilib import schema,sequence
from analysis_core import VERSION

UPGRADE='{B08B3C0E-EC00-4FB9-BE89-7F4BF4D58432}'
APP='FiberMonitor-v'+VERSION


def guid(key):
    return '{'+str(uuid.uuid5(uuid.UUID(UPGRADE),key)).upper()+'}'


def build():
    if not m.AMD64:
        raise ValueError('Requires 64-bit Python')
    os.chdir(Path(__file__).resolve().parent/'dist'/APP)
    exe=Path(APP+'.exe')
    if not exe.is_file() or not Path('Manual.pdf').is_file():
        raise FileNotFoundError('Build executable and manual first')
    files=sorted(p for p in Path('.').rglob('*') if p.is_file())
    if any(not str(p).isascii() for p in files):
        raise ValueError('Use ASCII payload paths')
    db=m.init_database('../'+APP+'-x64.msi',schema,'Fiber Monitor',guid(VERSION),VERSION,'Fiber Monitor')
    m.add_tables(db,sequence)
    def add(table,*rows):
        m.add_data(db,table,rows)
    add('Property',('UpgradeCode',UPGRADE),('SecureCustomProperties','PREVIOUS;NEWER'),
        ('ARPNOMODIFY','1'))
    add('TextStyle',('Normal','Tahoma',10,None,0))
    add('Property',('DefaultUIFont','Normal'))
    add('InstallUISequence',('Welcome','NOT Installed',1250))
    dialog=m.Dialog(db,'Welcome',50,50,335,145,3,'Fiber Monitor '+VERSION,'Go','Go','Cancel')
    dialog.text('Title',18,16,300,70,3,'Install Fiber Monitor '+VERSION+' for this user? [INSTALLDIR] will contain the program and manual. Shortcuts will appear on the desktop and Start menu.')
    dialog.pushbutton('Go',160,108,75,22,3,'Install','Cancel').event('EndDialog','Return')
    dialog.pushbutton('Cancel',245,108,75,22,3,'Cancel','Go').event('EndDialog','Exit')
    for name,msg in [('ExitDialog','Setup completed.'),('FatalError','Setup failed.'),('UserExit','Setup cancelled.')]:
        dlg=m.Dialog(db,name,50,50,310,105,3,'Fiber Monitor','OK','OK','OK')
        dlg.text('Result',18,20,280,35,3,msg)
        dlg.pushbutton('OK',210,65,75,22,3,'Close',None).event('EndDialog','Return')
    add('Upgrade',(UPGRADE,None,VERSION,None,0,None,'PREVIOUS'),
        (UPGRADE,VERSION,None,None,258,None,'NEWER'))
    add('LaunchCondition',('Installed OR NOT NEWER','A newer version is already installed.'))
    # FindRelatedProducts precedes the downgrade check. Remove old files inside the transaction.
    for table in ('InstallExecuteSequence','InstallUISequence'):
        db.OpenView(f"UPDATE {table} SET Sequence=300 WHERE Action='LaunchConditions'").Execute(None)
    db.OpenView("UPDATE InstallExecuteSequence SET Sequence=1510 WHERE Action='RemoveExistingProducts'").Execute(None)
    add('Directory',('TARGETDIR',None,'SourceDir'),('LocalAppDataFolder','TARGETDIR','.'),
        ('ProgramsDir','LocalAppDataFolder','Programs'),('INSTALLDIR','ProgramsDir','FIBERM~1|FiberMonitor'),
        ('DesktopFolder','TARGETDIR','.'),('ProgramMenuFolder','TARGETDIR','.'))
    add('Feature',('Main',None,'Fiber Monitor',None,1,1,'INSTALLDIR',0))
    cab=m.CAB('Payload')
    dirs={Path('.'):'INSTALLDIR'}
    for i,d in enumerate(sorted({p for f in files for p in f.parents if p!=Path('.')})):
        dirs[d]='Dir'+str(i)
        add('Directory',(dirs[d],dirs[d.parent],f'D{i:07}|{d.name}'))
    for i,p in enumerate(files):
        comp='Comp'+str(i)
        key='File'+str(i)
        add('Component',(comp,guid(str(p).lower()),dirs[p.parent],256,None,key))
        add('FeatureComponents',('Main',comp))
        seq,_=cab.append(str(p),p.name,key)
        add('File',(key,comp,f'F{i:07}|{p.name}',p.stat().st_size,None,None,512,seq))
        if p==exe:
            for folder in ('DesktopFolder','ProgramMenuFolder'):
                add('Shortcut',('Link'+folder,folder,'FIBERM~1|Fiber Monitor',comp,
                                '[#'+key+']',None,'Fiber Monitor',None,None,None,1,'INSTALLDIR'))
    cab.commit(db)
    db.Commit()
    print(APP,len(files),'files')


if __name__=='__main__':
    build()
