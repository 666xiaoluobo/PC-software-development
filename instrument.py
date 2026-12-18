"""One-shot 86142B adapter. Hardware is opened only on explicit request."""
from dataclasses import dataclass
from threading import Event
import re
import numpy as np


@dataclass(frozen=True)
class Scan:
    address: str = 'GPIB0::23::INSTR'
    start: float = 1220.
    stop: float = 1480.
    points: int = 2001
    timeout: int = 10000

    def validate(self):
        m=re.fullmatch(r'GPIB[0-9]+::([0-9]{1,2})::INSTR',self.address)
        if not m or int(m[1])>30:
            raise ValueError('请检查 GPIB 地址和主地址 0～30')
        if not (350<=self.start<self.stop<=2000 and self.stop-self.start>=.199999):
            raise ValueError('起止波长应递增，跨度至少 0.2 nm')
        if not 3<=self.points<=10001 or not 100<=self.timeout<=60000:
            raise ValueError('点数或超时设置无效')


class MockBus:
    def __init__(self,cfg,fault='正常'):
        self.cfg=cfg
        self.fault=fault
        self.closed=False
        self.commands=[]
        x=np.linspace(cfg.start,cfg.stop,cfg.points)
        c=-3-sum(15/(1+((x-v)/5)**2) for v in (1260,1335,1383,1423))
        b=-21+.003*(x-1300)
        self.channels={'A':b+c,'B':b,'C':c}

    def write(self,cmd):
        self.commands.append(cmd)

    def query(self,cmd):
        self.write(cmd)
        if cmd=='*IDN?':
            return 'MOCK,86142B,OFFLINE,1.0'
        if self.fault=='超时' and '*OPC?' in cmd:
            raise TimeoutError('模拟扫描超时')
        if cmd.startswith('TRAC'):
            if self.fault=='断连':
                raise ConnectionError('模拟总线断开')
            data=self.channels[cmd[-1]]
            if self.fault=='点数不符' and cmd.endswith('C'):
                data=data[:-1]
            return ','.join(map(str,data))
        return {'INIT:IMM;*OPC?':'1','SENS:WAV:STAR?':str(self.cfg.start*1e-9),
                'SENS:WAV:STOP?':str(self.cfg.stop*1e-9),'SENS:SWE:POIN?':str(self.cfg.points),
                'SYST:ERR?':'0,"No error"'}[cmd]

    def close(self):
        self.closed=True


class Instrument:
    def __init__(self,cfg,real=False,fault='正常'):
        self.cfg,self.real,self.fault=cfg,real,fault
        self.cancelled=Event()
        self.bus=self.manager=None

    def cancel(self):
        self.cancelled.set()

    def check(self):
        if self.cancelled.is_set():
            raise InterruptedError('已取消')

    def query(self,cmd):
        self.check()
        reply=self.bus.query(cmd).strip()
        self.check()
        return reply

    def connect(self):
        self.cfg.validate()
        self.check()
        if self.real:
            import pyvisa
            self.manager=pyvisa.ResourceManager()
            self.bus=self.manager.open_resource(self.cfg.address,open_timeout=self.cfg.timeout)
            self.bus.timeout=self.cfg.timeout
        else:
            self.bus=MockBus(self.cfg,self.fault)
        model=self.query('*IDN?')
        if '86142B' not in model.upper().split(',')[1:2]:
            raise ValueError('型号不匹配，已停止配置：'+model[:100])
        return model

    def configure(self):
        cfg=self.cfg
        for cmd in ('INIT:CONT OFF','FORM ASCII',f'SENS:WAV:STAR {cfg.start}NM',
                    f'SENS:WAV:STOP {cfg.stop}NM',f'SENS:SWE:POIN {cfg.points}'):
            self.check()
            self.bus.write(cmd)

    def read_frame(self):
        if float(self.query('INIT:IMM;*OPC?'))!=1:
            raise TimeoutError('仪器未确认扫描完成')
        start=float(self.query('SENS:WAV:STAR?'))*1e9
        stop=float(self.query('SENS:WAV:STOP?'))*1e9
        n=float(self.query('SENS:SWE:POIN?'))
        if n!=self.cfg.points or not np.allclose([start,stop],[self.cfg.start,self.cfg.stop],atol=.001,rtol=0):
            raise ValueError('回读的波长范围或点数与设置不一致')
        traces=[]
        for channel in 'ABC':
            vals=np.array(self.query('TRAC:DATA:Y? TR'+channel).split(','),float)
            if len(vals)!=n or not np.isfinite(vals).all():
                raise ValueError(f'轨迹 {channel} 点数或数值异常')
            traces.append(vals)
        error=self.query('SYST:ERR?')
        if int(error.split(',')[0]):
            raise ValueError('仪器报告错误 '+error)
        return np.column_stack((np.linspace(start,stop,int(n))*1e-9,*traces))

    def close(self):
        try:
            if self.bus is not None:
                self.bus.close()
        finally:
            if self.manager is not None:
                self.manager.close()

    def run(self,scan=False):
        try:
            identity=self.connect()
            if not scan:
                return identity,None
            self.configure()
            return identity,self.read_frame()
        finally:
            self.close()
