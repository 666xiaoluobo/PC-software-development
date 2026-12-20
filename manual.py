"""Generate the local illustrated guide from a full verification run."""
import sys
from pathlib import Path
from pypdf import PdfReader
import os
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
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


PAGES=[
('打开光谱，选择分析通道','monitor',
'打开数据目录，在左侧选择批次与文件。使用通用分析时，先选通道和寻峰或寻谷，再选择需要观察的指标。',
'四列仪器文件中，C 为归一化信号，A、B 是两路功率。若数据只有一条曲线，可直接分析这一列。',
'自定义 CSV 用列映射指定波长列、测量列与单位。波长统一到 nm。更改信号单位只改标签，请核对数值含义。',
'软件不从文件序号推断实验物理量。'),
('选出需要分析的帧','choose',
'在光谱分析页点击选帧，按原批次序号选取数据。核对列表中的文件名，避免把序号当作实验值。',
'应用后，叠加、追踪和拟合使用选中帧。要比较两次处理，请分别存档并保留原始目录。',
'切换选帧范围后，请重新核对参考帧与特征编号。原始文件不会被修改。',
'只需在当前窗口操作，无需切换到独立回放页。'),
('调节滤波强度与读数来源','filter',
'打开预处理，选择滤波方法。调节对应参数，在原谱与处理谱对照中检查尖峰是否被抹平或合并。',
'默认在处理谱上寻找候选，再从原谱局部拟合读数。勾选用处理谱读数后，局部拟合也使用处理谱。',
'对比不同批次时，尽量保持波长采样间隔、滤波设置和读数来源一致。半高宽和显著度取自候选检测。',
'滤波可能改变特征位置和高度。先用少量代表帧核对。'),
('限定区间与人工补选','parameters',
'按信号形态选择寻峰或寻谷。缩小波长范围可以排除与当前实验无关的结构。',
'设置显著度和间距后检查各帧。若弱特征被遗漏，可在谱图上按住 Shift 单击补选中心。',
'按住 Ctrl 单击特征可切换选择。检查叠加图，确认追踪的是同一条谱线，尤其注意交叉或消失的位置。',
'未定位时保留缺失，不把零当作测量值。'),
('核对多条特征轨迹','tracking',
'在特征菜单中选择一条或多条轨迹。在波长、强度和宽度等指标间切换，观察随帧变化的趋势。',
'全谱极值可能来自不同的峰或谷。若要研究同一共振结构的变化，请使用对应编号的特征强度或特征波长。',
'在趋势图中核对参考帧。改动通道、寻峰方向或选帧后，重新检查编号对应的实际波长。',
'半高宽按显著度的一半计算，人工中心未匹配自动候选时可能没有宽度。'),
('填写实际实验变量','variable',
'点击实验变量，填写物理量名称、单位和各文件对应的数值。无量纲可用 1。截图中的位移是演示值。',
'等间隔实验可输入起点和步长生成序列，降序可用负步长。重复测量可填写相同数值。',
'不等间隔实验可逐行修改，或按文件名导入 CSV。表头为文件名、物理量、单位、数值。没有实测值的帧留空。',
'检查文件名与数值的对应关系，尤其是只选择了部分帧时。'),
('对比灵敏度与残差','dipfit',
'选择线性拟合，再从响应菜单切换波长变化、特征波长、特征强度、强度变化、半高宽或显著度。',
'每条轨迹至少需要三个不同的有效实验值。变化量拟合以该轨迹有效样本均值为基准。斜率保留正负号。',
'同一指标按斜率绝对值排序。先核对样本和区间，再看 R²、RMSE 与残差。可导出图表和数据复核。',
'图中位移为软件测试序列，斜率不能作为传感器标定系数。'),
('按需使用温度补偿','temperature',
'仅对适用的 C 通道实验选择 MI 或 LPFG S3 模板，核对固定窗口、标定系数和参考帧。',
'输入已知温差或逐帧温度。检查参考帧和当前帧的温度是否齐全，复核超范围及残差提示。',
'结果表示相对参考条件的湿度变化。通用分析无需温度数据，切回后即可分析其他物理量。',
'不提供四谷联合反演。使用前请独立验证模型对样品的适用性。'),
('保存与复核历史','history',
'存档后到历史记录查看或导出。通用记录包含实验变量、通道、峰谷方向、处理设置和文件摘要。',
'复算前打开原数据目录。若使用列映射，请先恢复相同映射。文件改名、内容改变或序号不匹配会阻止复算。',
'旧模拟、四谷映射与联合反演记录可供查阅和导出。历史记录不替代原始光谱备份。',
'请将原始文件、实验变量表和结果一起备份。'),
('手动采集一帧','devices',
'在设备管理中核对 GPIB 地址、保存目录与仪器配置。检查 VISA 环境，再执行连接操作。',
'每次手动触发仅采集一帧。默认按纯数字编号保存 CSV。核实保存状态、文件名和曲线后再继续。',
'若保存失败，使用保存重试。返回光谱分析打开保存目录，核对新文件和通道。',
'本版仅验证了模拟总线流程，尚未完成真实光谱仪联调。')]


def manual(source,target):
    register()
    pdf=Canvas(str(target),pagesize=A4)
    pdf.setTitle('光谱传感采集与分析系统 · 用户手册 V'+VERSION)
    def label(x,y,s,size=11,color=INK):
        pdf.setFillColor(HexColor(color))
        pdf.setFont(FONT,size)
        pdf.drawString(x,y,s)
    for n,(title,shot,*blocks) in enumerate(PAGES,1):
        pdf.bookmarkPage(shot)
        pdf.addOutlineEntry(title,shot)
        label(36,795,'光谱传感采集与分析系统    /    用户手册                                     WINDOWS    •    V'+VERSION,11,TEAL)
        label(36,747,f'{n:02}   {title}',24)
        pdf.drawImage(str(source/(shot+'.png')),36,402,523,321,preserveAspectRatio=True)
        for i,block in enumerate(blocks[:-1]):
            label(36,366-88*i,f'0{i+1}',13,BLUE)
            lines=['']
            for ch in block:
                if stringWidth(lines[-1]+ch,FONT,11)>474:
                    lines.append('')
                lines[-1]+=ch
            assert len(lines)<=4
            for j,line in enumerate(lines):
                label(70,366-88*i-18*j,line)
        pdf.setFillColor(HexColor('#e7f6f4'))
        pdf.roundRect(36,70,523,43,6,fill=1,stroke=0)
        assert stringWidth(blocks[-1],FONT,10)<493
        label(48,88,blocks[-1],10,TEAL)
        label(36,35,'本地测试界面    /    示例数据仅供操作演示',9)
        label(515,35,f'{n}  /  {len(PAGES)}',9)
        pdf.showPage()
    pdf.save()
    pages=PdfReader(target).pages
    assert len(pages)==len(PAGES) and all(item[0] in p.extract_text() for item,p in zip(PAGES,pages))


if __name__=='__main__':
    manual(Path(sys.argv[1]),Path('dist')/('FiberMonitor-v'+VERSION)/'Manual.pdf')
