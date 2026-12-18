import os
os.environ['QT_QPA_PLATFORM']='windows'
from main import *
from tempfile import TemporaryDirectory
app=QApplication([])
app.setFont(QFont('Microsoft YaHei UI',10))
win=Window()
win.resize(1440,880)
win.setAttribute(Qt.WA_DontShowOnScreen);win.show()
def grab(name):
    app.processEvents()
    pix=win.grab()
    pix.save(name+'.png')
grab('monitor')
for i in range(7):
    win.nav.setCurrentRow(i)
    app.processEvents()
win.nav.setCurrentRow(1)
assert len(win.data)==31
count=0
for j in range(len(win.data)):
    win.group.setCurrentIndex(j)
    for i in range(len(win.seq)):
        win.files.setCurrentRow(i)
        assert win.seek.value()==i
        assert win.info.text().startswith(win.seq[i][0])
        count+=1
    for k in [1,2,0]:
        win.channel.setCurrentIndex(k)
assert count==259
win.group.setCurrentIndex(next(i for i,g in enumerate(win.data) if g.endswith('厚sio2/湿度-上升')))
win.files.setCurrentRow(3)
grab('replay')
with TemporaryDirectory() as tmp:
    for sim in [False,True]:
        win.mode(sim)
        win.save(tmp+str('/%s.csv'%sim))
        with open(tmp+'/%s.csv'%sim,encoding='utf-8-sig') as f:
            assert len(list(csv.reader(f)))==1+len(win.seq)
win.theme()
win.toggle()
for i in range(37): win.step(1)
grab('simulation')
for i in range(23): win.step(1)
assert not win.timer.isActive()
win.nav.setCurrentRow(1)
assert not win.sim
print('OK')
