from pathlib import Path
from PySide6.QtGui import QIcon,QPainter,QPixmap,QColor,QFont
from PySide6.QtWidgets import QSplashScreen


def launch_screen(app,version):
    mark=QIcon(str(Path(__file__).with_name('fiber.ico')))
    app.setWindowIcon(mark)
    app.setApplicationVersion(version)
    canvas=QPixmap(880,316)
    canvas.setDevicePixelRatio(2)
    canvas.fill(QColor('#102d50'))
    p=QPainter(canvas)
    mark.paint(p,30,43,72,72)
    p.setPen(QColor('#70e6d5'))
    p.setFont(QFont('Segoe UI',10,QFont.Bold))
    p.drawText(122,49,'FIBER MONITOR     /     V'+version)
    p.setPen(QColor('#ffffff'))
    p.setFont(QFont('Microsoft YaHei UI',17,QFont.Bold))
    p.drawText(120,84,'光谱传感采集与分析系统')
    p.setFont(QFont('Microsoft YaHei UI',10))
    p.drawText(122,115,'离线工作区   ·   正在加载本地光谱')
    p.end()
    splash=QSplashScreen(canvas)
    splash.show()
    app.processEvents()
    return splash


if __name__=='__main__':
    from PIL import Image,ImageDraw
    import math
    img=Image.new('RGBA',(256,256))
    draw=ImageDraw.Draw(img)
    draw.rounded_rectangle((0,0,255,255),54,fill='#1164cc')
    draw.line([(x,68+int(109*math.exp(-((x-100)/24)**2)+68*math.exp(-((x-178)/17)**2))) for x in range(26,231)],fill='white',width=16,joint='curve')
    draw.ellipse((80,157,120,197),fill='#55f4d1',outline='#1164cc',width=6)
    img.save('fiber.ico',sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
