"""Local provenance for a file in its batch, keyed by name and content digest."""
from datetime import date
import sqlite3
from records import export_rows,parse_table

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
