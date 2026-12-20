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
('启动与安装','home',
 'Windows x64｜解压完整便携包，保留 _internal 目录，双击 FiberMonitor 主程序。也可使用当前用户 MSI 安装包，确认来源后点击 Install。',
 '安装版｜从桌面或开始菜单启动。手册位于 %LOCALAPPDATA%\\Programs\\FiberMonitor。升级前请关闭程序并备份数据库，在 Windows 已安装的应用中可卸载 Fiber Monitor。',
 '首次运行｜按 Ctrl + O 选择包含实验子目录的根目录。选择分析指标后可同时查看光谱和趋势。F11 切换全屏，小屏自动切换紧凑布局。',
 '点击展开光谱可收起趋势图，再点显示趋势恢复。'),
('手动采集与数字编号','devices',
 '设备管理｜实机须确认 GPIB 地址、扫描范围、点数及 A、B、C 通道配置。识别只检查连接。实机尚待联调。',
 '选择保存目录｜每个实验单独建文件夹。点击手动采集一帧，成功后自动写入 1.csv、2.csv 等文件，按现有最大数字续号。采集完成后检查日志中的完整路径。',
 '保存失败｜保留当前帧，可更换目录后点击重试保存。待保存期间不能再次采集。保存后使用打开目录读取新光谱。',
 '原始光谱由设备页保存。存档保存分析记录。真实扫描会修改仪器设置。'),
('选帧分析','choose',
 '在监测主页｜打开本地实验批次，点击选帧。按左侧序号勾选，也可以输入 1,3,5-8 或 1:2:9。每一行同时显示原始文件名。',
 '点击应用｜自动去重并按原批次顺序处理。滤波、寻谷、趋势、拟合和导出使用当前选择。整批叠加仅包含已选帧。',
 '恢复全部｜再次点击选帧，点全选并应用。切换实验批次恢复整批范围。存档可保留选帧结果。',
 '更改范围会重新跟踪。跨帧间隔变大时，请复核谷号、映射、参考帧及标定。'),
('从文件到参考帧','replay',
 '监测主页｜选择批次和定位模板。示例使用厚 sio2 升湿序列，选择 MI 厚膜升湿。点击文件选择当前帧，Ctrl + 左右键逐帧查看。',
 '设置参考｜本地示例选 3.csv，点击设为参考，切换四谷反演后查看 2.csv。ΔRH 与 ΔT 表示相对变化，切换批次或定位模板后需要重新选择参考。',
 '异常处理｜若列表出现感叹号，悬停查看原因。先核对模板与覆盖波段，再检查主页的拟合点。缺谷或定位分歧时请保留空值。',
 '文件按名称自然排序。分析序号对应原批次位置。'),
('光谱预处理与搜索波段','filter',
 '从主页进入｜选择全谱自动跟踪和 C 通道，点击预处理。灰蓝线为原谱，橙线随参数变化。原谱模式关闭滤波。移动平均、中值和二次 SG 使用奇数窗口，SG 至少 5 点。',
 'FFT 低通｜输入保留的最高频点编号。数值越小，平滑越强。检查窄谷和两端是否变形。滤波只用于发现候选，谷底位置与强度仍取自原谱。',
 '限定波段｜拖动左右边界或填写起止波长。点击应用并重新跟踪后整批生效。取消限定可恢复全谱搜索。',
 '改动参数后请重新核实轨迹编号、四谷映射、参考帧和标定。'),
('整批叠加与多指标拟合','overlay',
 '对照｜主页可在当前原谱、原谱对照、整批原谱和整批滤波间切换。整批取当前实验组，切换文件可突出对应曲线。异常波长帧仅供原谱查看。',
 '拟合｜在下方趋势图中，选择湿度拟合或温度拟合，再选择波移、波长或 C 谷底强度。每次只画一种响应量，可同时比较多个谷。',
 '核查｜波移以各谷有效样本的平均波长为零。另一工况变化时按其均值校正。切换残差检查偏离点，再导出图或拟合参数。',
 '不同响应量的单位不同，灵敏度仅在同一指标内排序。'),
('全谱寻谷与独立跟踪','tracking',
 '加载实验批次｜默认按归一化 C 光谱全谱搜索。图中 P1 至 P7 是当前批次的轨迹编号。每个谷独立检查，粗定位只供观察。多谷菜单可勾选需要显示的轨迹。',
 '人工选谷｜在 C 光谱上按住 Ctrl 单击切换最近轨迹，按住 Shift 单击添加本帧人工中心。也可点选谷与参数，以逗号分隔输入波长。清空并应用可撤销本帧人工中心。',
 '跟踪与导出｜短暂缺谷在趋势图中断开，超出允许缺失帧数后使用新编号。可导出整批轨迹 CSV。存档可保留参数、人工中心和映射，复算需原始光谱。',
 'P 编号只在当前批次及配置下有效。修改参数后须重新核对轨迹和通道。'),
('参数调整与四谷映射','parameters',
 '检测参数｜平滑点数取奇数。最小显著度、半高宽和谷间距共同抑制噪声。降低阈值可检出弱谷，也可能增加误检。请查看原谱核对。',
 '跨帧跟踪｜最大位移限制与上次观测的距离，相邻谷较近时自动收窄。每条轨迹默认允许连续缺失两帧。修改设置并应用将重新处理当前批次。',
 '第五章四谷映射｜确认样品和系数对应关系后，按波长升序指定 D1 至 D4。选择四谷均通过双方法检查的帧作为参考，再选择四谷反演。旧模板可从定位下拉框手动切换。',
 '映射不证明标定适用。缺谷、定位分歧、顺序错误时拦截反演，其他谷仍可跟踪。'),
('多谷跟踪与灵敏度拟合','dipfit',
 '手动选择｜在监测主页下方选择分析指标。点多谷勾选目标轨迹，可设置跟踪排序依据。波长变化取手动参考帧，未设时取首个有谷位的帧。失谷处断开。',
 '拟合工况｜选湿度拟合或温度拟合。实验模式点工况，逐帧填独立记录或导入 CSV，应用前可导出留存。恒定的另一变量也要填写。',
 '查看结果｜整批计算，圆点为校正响应，直线为拟合。所选谷中斜率绝对值最大者排首位并加粗。点击彩色谷号查看斜率、截距、拟合优度和残差，导出趋势可存 PNG 或 PDF。',
 '截图中的工况仅作操作示例。拟合结果不自动写入标定版本，实谱工况仅本次会话有效。'),
('标定与温度补偿','calibration',
 '参数标定｜导入独立标定点或双击编辑系数。核查样品、涂覆状态与单位，填写版本说明，另存版本并应用。离开前保存编辑。',
 '逐帧温度补偿｜先设置参考，再打开温度表。导出模板后按原始文件名填写各帧实际温度（℃），包括参考帧。重新导入并应用，缺失温度留空。',
 '结果留存｜核对参考温度及温差，点击存档。在历史记录中检索并导出快照。重新打开原始数据根目录可载入复算，修改后另行存档。',
 '整批温差填零表示假定等温。没有外部温度记录时请勿补造温度。'),
('历史记录与系统设置','history',
 '存档｜在主页核对所选范围后点击存档。历史记录支持检索、筛选及导出 CSV。快照保存分析结果，原始光谱需单独留存。',
 '载入复算｜打开原目录后选择记录。程序核对文件名及摘要，使用当前质量阈值复算。旧模拟数据仅可查看和导出。',
 '系统设置｜可设置默认光谱目录、主题、图表 DPI 和解算质量门限。目录在下次启动时读取。回代 RMS 和最大单谷残差门限为零时关闭拦截。',
 '保存数据库前请关闭软件，并按原有目录结构备份原始光谱。')]


def manual(source,target):
    register()
    pdf=Canvas(str(target),pagesize=A4)
    pdf.setTitle('光纤温湿度监测系统 · 用户手册 V'+VERSION)
    def label(x,y,s,size=11,color=INK):
        pdf.setFillColor(HexColor(color))
        pdf.setFont(FONT,size)
        pdf.drawString(x,y,s)
    for n,(title,shot,*blocks) in enumerate(PAGES,1):
        pdf.bookmarkPage(shot)
        pdf.addOutlineEntry(title,shot)
        label(36,795,'光纤温湿度监测系统    /    用户手册                                     WINDOWS    •    V'+VERSION,11,TEAL)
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
