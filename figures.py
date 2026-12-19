"""White-background 160 × 96 mm research plots from numeric series."""
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt, QRectF, QPointF, QSizeF, QBuffer, QIODevice, QMarginsF
from PySide6.QtGui import (QPainter,QPdfWriter,QImage,QFont,QPen,QColor,QPainterPath,QPageSize)

INK='#182e48'
COLORS=['#145eaf','#cb5818','#148274','#8244b4','#9e2556','#56677c']


def ticks(a,b):
    raw=(b-a)/6
    base=10**np.floor(np.log10(raw))
    step=next(v*base for v in (1,2,2.5,5,10) if v*base>=raw)
    values=np.arange(np.ceil(a/step),np.floor(b/step)+1)*step
    precision=max(0,int(np.ceil(-np.log10(step)))+1)
    return [(v,np.format_float_positional(float(v) if v else 0.,precision=precision,trim='-')) for v in values]


def paint(p,title,xlabel,ylabel,bounds,series,marks):
    p.setRenderHint(QPainter.Antialiasing)
    p.fillRect(QRectF(0,0,1600,960),Qt.white)
    font=QFont('Microsoft YaHei UI')
    font.setPixelSize(29)
    p.setFont(font)
    def text(x,y,w,h,s):
        p.setPen(QColor(INK))
        p.drawText(QRectF(x,y,w,h),Qt.AlignCenter,p.fontMetrics().elidedText(s,Qt.ElideMiddle,int(w)))
    text(35,14,1530,60,title)
    x0,x1=bounds[0]
    y0,y1=bounds[1]
    if x1<=x0 or y1<=y0:
        raise ValueError('无有效坐标范围')
    box=QRectF(175,161,1360,654)
    def point(x,y):
        return QPointF(box.left()+(x-x0)*box.width()/(x1-x0),box.bottom()-(y-y0)*box.height()/(y1-y0))
    for v,label in ticks(x0,x1):
        pos=point(v,y0)
        p.setPen(QPen(QColor('#dae2eb'),1))
        p.drawLine(pos,point(v,y1))
        text(pos.x()-100,827,200,44,label)
    for v,label in ticks(y0,y1):
        pos=point(x0,v)
        p.setPen(QPen(QColor('#dae2eb'),1))
        p.drawLine(pos,point(x1,v))
        text(49,pos.y()-20,119,40,label)
    p.setPen(QPen(QColor(INK),2))
    p.drawRect(box)
    text(180,881,1350,58,xlabel)
    p.save()
    p.translate(26,488)
    p.rotate(-90)
    text(-310,-24,620,48,ylabel)
    p.restore()
    keys=list(range(len(series)))
    if len(keys)>24 and all(line[0].startswith('#') for line in series):
        keys=np.linspace(0,len(series)-1,8,dtype=int).tolist()
    positions={key:i for i,key in enumerate(keys[:24])}
    columns=min(12,max(1,len(keys)))
    width=1420/columns
    multiple=len(keys)>columns
    for idx,(name,x,y,color,dots) in enumerate(series):
        if not len(x):
            continue
        if idx in positions:
            slot=positions[idx]
            left=100+(slot%columns)*width
            ykey=(88+33*(slot//columns)) if multiple else 110
            p.setPen(QPen(QColor(color),5))
            p.drawLine(QPointF(left,ykey),QPointF(left+30,ykey))
            text(left+31,ykey-20,width-32,40,name.split()[0] if multiple else name)
        p.save()
        p.setClipRect(box)
        path=QPainterPath()
        start=True
        for a,b in zip(x,y):
            if not np.isfinite(a) or not np.isfinite(b):
                start=True
                continue
            pos=point(a,b)
            if start:
                path.moveTo(pos)
                start=False
            else:
                path.lineTo(pos)
            if dots is True or (isinstance(dots,tuple) and dots[0]<=a<=dots[1]):
                p.setBrush(QColor(color))
                p.drawEllipse(pos,4,4)
        if isinstance(dots,dict):
            p.setBrush(QColor(color))
            for a,b in zip(*dots['samples']):
                p.drawEllipse(point(a,b),5,5)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(color),3))
        p.drawPath(path)
        p.restore()
    for label,x,y in marks:
        q=point(x,y)
        if box.contains(q):
            p.setBrush(QColor('#c25212'))
            p.setPen(Qt.NoPen)
            p.drawEllipse(q,6,6)
            text(q.x()-40,q.y()+(8 if q.y()<757 else -53),80,44,label)


def write_chart(path,dpi,*args):
    path=Path(path)
    buf=QBuffer()
    buf.open(QIODevice.WriteOnly)
    if path.suffix.lower()=='.pdf':
        device=QPdfWriter(buf)
        device.setPageSize(QPageSize(QSizeF(160,96),QPageSize.Millimeter))
        device.setPageMargins(QMarginsF(0,0,0,0))
        device.setResolution(dpi)
    elif path.suffix.lower()=='.png':
        device=QImage(round(dpi*160/25.4),round(dpi*96/25.4),QImage.Format_RGB32)
        device.setDotsPerMeterX(round(dpi/.0254))
        device.setDotsPerMeterY(round(dpi/.0254))
    else:
        raise ValueError('请选择 PNG 或 PDF')
    painter=QPainter(device)
    try:
        painter.scale(device.width()/1600,device.height()/960)
        paint(painter,*args)
    finally:
        painter.end()
    if isinstance(device,QImage) and not device.save(buf,'PNG'):
        raise OSError('图像编码失败')
    del device
    buf.close()
    with path.open('xb') as out:
        out.write(bytes(buf.data()))
