"""Local inputs, append-only calibration versions and immutable batch snapshots."""
import csv
import json
import sqlite3
import os
from pathlib import Path
from datetime import datetime
import numpy as np


def dump(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def check_matrix(values,n):
    k=np.asarray(values,dtype=float)
    if k.shape!=(n,2) or not np.isfinite(k).all() or np.max(abs(k))>1e9:
        raise ValueError('请检查系数的数量、单位与有限性')
    if np.linalg.norm(k[:,0])<1e-9 or (n==4 and np.linalg.matrix_rank(k)<2):
        raise ValueError('湿度系数不能全为零，四谷矩阵必须满秩')
    return k


def fit(points,n):
    """Through-origin regression on independently known changes, in pm."""
    a=np.asarray(points,dtype=float)
    if a.ndim!=2 or a.shape[1]!=2+n or len(a)<3 or not np.isfinite(a).all():
        raise ValueError('需要至少三组完整标定点')
    x,y=a[:,:2],a[:,2:]
    k,_,rank,_=np.linalg.lstsq(x,y,rcond=None)
    if rank!=2:
        raise ValueError('标定点需要独立的湿度、温度变化')
    return check_matrix(k.T,n),np.sqrt(np.mean((x@k-y)**2,axis=0))


def parse_table(path,columns):
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.reader(f)
        if next(reader,None)!=columns:
            raise ValueError('要求表头 '+','.join(columns))
        data=[r for r in reader if r]
        if not data or any(len(r)!=len(columns) for r in data):
            raise ValueError('数据为空或列数错误')
        return data


def temperatures(rows,names):
    result={}
    for name,value in rows:
        if name not in names or name in result:
            raise ValueError(f'未知或重复文件名 {name}')
        if value.strip():
            t=float(value)
            if not np.isfinite(t) or t < -273.15:
                raise ValueError(f'{name} 温度无效')
            result[name]=t
        else:
            result[name]=None
    return {k:v for k,v in result.items() if v is not None}


def offset(temps,name,ref):
    if ref not in temps or name not in temps:
        return None
    return temps[name]-temps[ref]


def export_rows(path,rows):
    with open(path,'x',encoding='utf-8-sig',newline='') as out:
        writer=csv.writer(out)
        for row in rows:
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])


class Store:
    def __init__(self,root=None):
        root=Path(root or os.getenv('FIBER_HOME') or Path(os.getenv('LOCALAPPDATA',Path.home()))/'FiberMonitor')
        root.mkdir(parents=True,exist_ok=True)
        self.path=root/'records.sqlite3'
        self.db=sqlite3.connect(self.path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS records(
                id INTEGER PRIMARY KEY, created TEXT NOT NULL,
                kind TEXT NOT NULL, batch TEXT NOT NULL, label TEXT NOT NULL,
                payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS lookup ON records(kind,batch,id);
        """)

    def add(self,kind,batch,label,payload):
        with self.db:
            return self.db.execute('INSERT INTO records(created,kind,batch,label,payload) VALUES(?,?,?,?,?)',
                (datetime.now().astimezone().isoformat(timespec='seconds'),kind,batch,label,dump(payload))).lastrowid

    def list(self,kind,term=''):
        return self.db.execute("""SELECT id,created,batch,label FROM records
            WHERE kind=? AND instr(lower(created||' '||batch||' '||label),lower(?))>0
            ORDER BY id DESC""",(kind,term)).fetchall()

    def get(self,idx):
        return json.loads(self.db.execute('SELECT payload FROM records WHERE id=?',(idx,)).fetchone()[0])
