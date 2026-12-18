"""Small native line icons at 2x resolution."""
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QIcon,QPixmap,QPainter,QColor,QPen

def icon(name,color='#dcecff'):
    pix=QPixmap(48,48)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color),1.75,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    def line(*v):
        for a,b in zip(v,v[1:]):
            p.drawLine(QPointF(*a),QPointF(*b))
    if name=='monitor':
        p.drawRoundedRect(QRectF(2,4,20,14),2,2)
        line((8,21),(16,21))
        line((5,11),(8,11),(10,8),(13,14),(16,10),(19,10))
    elif name=='play':
        p.drawEllipse(QPointF(12,12),9,9)
        line((10,8),(16,12),(10,16),(10,8))
    elif name=='wave':
        line((2,12),(6,12),(9,4),(13,20),(16,9),(18,12),(22,12))
    elif name=='sliders':
        for y,x in [(5,9),(12,16),(19,7)]:
            line((3,y),(x-2,y))
            line((x+2,y),(21,y))
            p.drawEllipse(QPointF(x,y),2,2)
    elif name=='clock':
        p.drawEllipse(QPointF(12,12),9,9)
        line((12,7),(12,12),(16,14))
    elif name=='plug':
        line((6,8),(18,8),(18,14),(15,17),(9,17),(6,14),(6,8))
        for x in (9,15):
            line((x,3),(x,8))
        line((12,17),(12,22))
    elif name=='settings':
        for r in (3,8):
            p.drawEllipse(QPointF(12,12),r,r)
        for a,b in [((12,1),(12,4)),((12,20),(12,23)),((1,12),(4,12)),((20,12),(23,12))]:
            line(a,b)
    elif name=='warning':
        line((12,3),(22,20),(2,20),(12,3))
        line((12,10),(12,14))
        line((12,17),(12,17.1))
    elif name=='bars':
        for x,h in [(5,10),(12,4),(19,14)]:
            p.drawRoundedRect(QRectF(x-2,h,4,20-h),1,1)
    p.end()
    return QIcon(pix)
