"""A4 report generated from an immutable, in-memory copy of the current batch."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import os
import numpy as np

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
from comparison import evaluate,display
from analysis_core import VERSION

FONT='FiberCN'
INK='#183655'
MUTED='#4a647c'
BLUE='#1464bc'
TEAL='#007d77'
LIGHT='#edf4fb'


def register():
    if FONT in pdfmetrics.getRegisteredFontNames():
        return
    folder=Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'
    for name in ('msyh.ttc','simhei.ttf','simsun.ttc'):
        if (folder/name).is_file():
            pdfmetrics.registerFont(TTFont(FONT,str(folder/name)))
            return
    raise ValueError('缺少中文字体，请安装微软雅黑、黑体或宋体')


def chart(c,x,y,w,h,grid,values,marks):
    left=x+46
    width=w-62
    lo,hi=min(grid),max(grid)
    low,high=min(values),max(values)
    pad=max(.01,(high-low)*.14)
    low,high=low-pad,high+pad
    def pos(a,b):
        return left+(a-lo)*width/(hi-lo),y+(b-low)*h/(high-low)
    c.setFont(FONT,8)
    c.setFillColor(HexColor(MUTED))
    c.setStrokeColor(HexColor('#d4e2ed'))
    c.setLineWidth(.45)
    for v in np.linspace(low,high,5):
        _,yy=pos(lo,v)
        c.line(left,yy,left+width,yy)
        c.drawRightString(left-6,yy-3,f'{v:.2f}')
    for v in np.linspace(lo,hi,6):
        xx,_=pos(v,low)
        c.drawCentredString(xx,y-14,f'{v:.2f}')
    c.drawCentredString(left+width/2,y-29,'波长 (nm)')
    c.saveState()
    c.translate(x+4,y+h/2)
    c.rotate(90)
    c.drawCentredString(0,0,'归一化光谱 (dB)')
    c.restoreState()
    c.setLineWidth(.85)
    c.setStrokeColor(HexColor(BLUE))
    curve=c.beginPath()
    for i,(a,b) in enumerate(zip(grid,values)):
        (curve.moveTo if i==0 else curve.lineTo)(*pos(a,b))
    c.drawPath(curve)
    c.setFillColor(HexColor('#b85212'))
    for i,v in (marks.items() if isinstance(marks,dict) else enumerate(marks)):
        a,b=pos(v,np.interp(v,grid,values))
        c.circle(a,b,2.4,stroke=0,fill=1)
        c.drawCentredString(a,b-11,('P' if isinstance(marks,dict) else 'D')+str(i+1))


def generate(w,path):
    register()
    i=w.files.currentRow()
    current=w.seq[i]
    snap=w.snapshot()
    data=[dict(zip(snap[0],row)) for row in snap[1:]]
    now=data[i]
    sigma=w.compare.sigma.value()
    methods,reason=evaluate(w,sigma)
    states=Counter(r['状态'] for r in data)
    valid=sum(r['试算ΔRH_%RH']!='' for r in data)
    blocked=sum('超出' in r['说明'] for r in data)
    rejected=sum('残差拦截' in r['说明'] for r in data)
    missing=sum('缺失' in r['说明'] for r in data)
    source='模拟采集 · 模型输入' if w.sim else '实验回放 · 相对试算'
    title='光纤温湿度监测实验报告'
    buffer=BytesIO()
    c=Canvas(buffer,pagesize=A4)
    c.setTitle(title)
    c.setAuthor('FiberMonitor '+VERSION)
    def text(y,s,x=38,size=10,color=INK,width=518):
        s=str(s).replace('\n',' ')
        if stringWidth(s,FONT,size)>width:
            while s and stringWidth(s+'…',FONT,size)>width:
                s=s[:-1]
            s+='…'
        c.setFillColor(HexColor(color))
        c.setFont(FONT,size)
        c.drawString(x,y,s)
    def rect(x,y,width,height,color):
        c.setFillColor(HexColor(color))
        c.rect(x,y,width,height,stroke=0,fill=1)
    def page(label):
        rect(0,826,596,16,INK)
        text(793,'FIBER MONITOR    /    V'+VERSION,size=10,color=BLUE)
        text(793,source,412,10,TEAL,154)
        text(755,label,size=20)
        rect(38,49,519,1,'#d2e1ed')
        text(28,now['快照时间']+'     ·     '+source,size=8,color=MUTED)
        text(28,f'{c.getPageNumber():02}',531,9)
    def table(y,heads,rows,widths,step=24):
        for idx,row in enumerate([heads,*rows]):
            rect(38,y-6,519,step,INK if not idx else LIGHT if idx%2 else '#ffffff')
            x=38
            for val,width in zip(row,widths):
                text(y+1,val,x+5,8.3,'#ffffff' if not idx else INK,width-9)
                x+=width
            y-=step
    page(title)
    text(722,w.scope(),color=MUTED)
    text(699,f"当前帧  {i+1} / {len(data)}    {current[0]}     ·     {now['方法']}     ·     参考  {now['参考文件'] or '—'}")
    for n,(key,value) in enumerate([('整批帧数',len(data)),('模型输入' if w.sim else '已输出试算',len(data) if w.sim else valid),
                                    ('异常场景' if w.sim else '定位待复核',sum(v for k,v in states.items() if k not in ('两法一致','仅回放','模型设定')))]):
        x=38+176*n
        rect(x,621,166,56,LIGHT)
        text(658,key,x+10,9,MUTED)
        text(632,value,x+10,17,BLUE)
    text(592,'01    当前帧归一化光谱 C'+('    /    寻谷 '+w.tracks.label if w.tracks else ''),size=12)
    chart(c,39,372,517,195,current[1],current[2][0],w.peaks(i) if w.tracks else current[3])
    text(312,'02    当前帧与批次质量',size=13)
    if w.tracks:
        text(287,'全谱 / nm    '+'   '.join(f'P{k+1} {v:.3f}' for k,v in w.peaks(i).items()),size=9)
    else:
        text(287,'谷位 / nm     '+('     '.join(f'D{j+1}  {z:.4f}' for j,z in enumerate(current[3])) or '未定位'))
    text(264,'状态分布     '+'    '.join(f'{k} × {v}' for k,v in states.items()),size=9)
    text(241,'当前说明     '+now['说明'])
    text(218,'系数版本     '+now['标定']+'     ·     定位模板  '+(now['定位配置'] or '模型中心')+('   '+w.mapping_label() if w.tracks else ''))
    if w.sim:
        conf=w.sim_config
        text(194,f"模拟条件     {conf['wave']}   {conf['period']} ms   {conf['noise']} dB   种子 {conf['seed']}   {conf['fault']}")
        text(172,f"设定幅度     ΔRH {conf['humidity']} %RH     ΔT {conf['temperature']} °C")
    else:
        text(194,'当前谱 SHA-256    '+now['SHA256'],size=8)
        text(172,'参考谱 SHA-256    '+(data[w.ref]['SHA256'] if w.ref is not None else '未选参考'),size=8)
    text(147,f'超跨度 {blocked} 帧    /    缺温 {missing} 帧    /    残差拦截 {rejected} 帧    /    当前标定适用性 {now["标定适用性"] or "模拟"}',size=9)
    text(125,'范围说明',size=11,color=TEAL)
    text(105,'统计覆盖整个载入批次。待复核按帧状态统计，不等于报警事件数。无独立参考时不评价整机准确度。',size=9)
    text(84,'模拟值来自正向模型。温差补偿中的温度为外部输入，四谷反演中的温度为相对变化量。',size=9)
    c.showPage()
    page('算法对比与参数依据')
    text(720,'03    六种双谷组合与四谷最小二乘',size=13)
    text(696,reason+'     ·     假定位移标准差 '+str(sigma)+' pm',size=9)
    table(658,['组合','尺度化 κ','σRH','σT','ΔRH','ΔT','四谷 RMS','状态'],
          [display(r) for r in methods],[46,70,64,57,64,58,77,83])
    text(455,'湿度单位 %RH，温度单位 °C，四谷 RMS 单位 pm。尺度化使用 25 %RH、20 °C。',size=9)
    text(434,'σ 为各谷独立同方差模型下的传播标准差。四谷 RMS 为对全部四谷的回代残差，不代表真值误差。',size=9)
    text(413,'若无有效四谷输入，仅列模型指标。超跨度不显示反演值。LPFG 不参与 MI 对比。',size=9)
    if w.sim and methods[-1][4] is not None:
        text(394,f'模拟四谷解减设定值    ΔRH 偏差 {methods[-1][4]-current[5]:+.4f} %RH    ΔT 偏差 {methods[-1][5]-current[6]:+.4f} °C',size=9,color=TEAL)
    text(369,'04    当前批次系数与质量控制',size=13)
    text(340,'系数矩阵按每行 [湿度 pm/%RH，温度 pm/°C] 排列。')
    import json
    k=json.loads(now['系数矩阵_json'] or '[]')
    table(304,['通道','湿度系数','温度系数'],[[f'D{j+1}',f'{h:.8g}',f'{t:.8g}'] for j,(h,t) in enumerate(k)],[100,210,209])
    if not k:
        text(277,'仅回放，未启用标定系数。')
    limits=w.journal.prefs
    text(152,f"当前阈值    |ΔRH| {limits['rh']} %RH     |ΔT| {limits['temp']} °C     RMS {limits['rms']} pm     （0 为关闭）")
    text(130,f"拦截上限    RMS {limits['gate_rms']} pm     单谷绝对残差 {limits['gate_peak']} pm     （0 为关闭）",size=9)
    text(108,'报告与 CSV 快照配合使用。计算依据由输入哈希、标定版本、参考帧及温差设置共同确定。',size=9)
    text(85,'已知温差和四谷反演使用不同约束。逐帧记录为空时不以零代替。',size=9)
    c.showPage()
    def number(v):
        return '—' if v=='' else f'{v:.3f}'
    for start in range(0,len(data),25):
        page('逐帧记录    /    '+now['方法'])
        text(721,w.scope(),color=MUTED)
        text(697,'ΔRH 单位 %RH，温度单位 °C，残差单位 pm。模拟列值为输入设定值，空项以横线表示。',size=9)
        records=[]
        for j,r in enumerate(data[start:start+25],start+1):
            rh,t=(r['模拟ΔRH_%RH'],r['模拟ΔT_°C']) if w.sim else (r['试算ΔRH_%RH'],r['试算ΔT_°C'])
            records.append([j,r['编号'],r['状态'],number(r['外部温度_°C']),number(rh),number(t),number(r['残差RMS_pm']),'超出单项试验跨度' if '超出' in r['说明'] else r['说明']])
        table(661,['序号','文件 / 帧','定位','外部温度','ΔRH','ΔT','RMS','说明'],records,[32,75,65,55,51,49,55,137],22)
        c.showPage()
    c.save()
    with Path(path).open('xb') as out:
        out.write(buffer.getvalue())
