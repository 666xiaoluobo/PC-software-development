"""Generate the local illustrated guide from a full verification run."""
import sys
from pathlib import Path
from reporting import Canvas,A4,HexColor,FONT,register,stringWidth,VERSION,INK,TEAL,BLUE
from pypdf import PdfReader

PAGES=[
('启动与安装','home',
 'Windows x64｜解压完整便携包，保留 _internal 目录，双击 FiberMonitor 主程序。也可使用当前用户 MSI 安装包，确认来源后点击 Install。',
 '安装版｜从桌面或开始菜单启动。手册位于 %LOCALAPPDATA%\\Programs\\FiberMonitor。升级前请关闭程序并备份数据库，在 Windows 已安装的应用中可卸载 Fiber Monitor。',
 '首次运行｜按 Ctrl + O 选择包含实验子目录的根目录。没有本地数据可切换模拟采集。F11 切换全屏，小屏自动切换紧凑布局。',
 '离线版保留 GPIB 接口。没有实机时请使用本地回放和模拟采集。'),
('从文件到参考帧','replay',
 '实验回放｜选择批次和定位模板。示例使用厚 sio2 升湿序列，选择 MI 厚膜升湿。左侧点选文件，空格暂停或继续，Ctrl + 左右键逐帧查看。',
 '设置参考｜本地示例选 3.csv，点击设为参考，切换四谷反演后查看 2.csv。ΔRH 与 ΔT 表示相对变化，切换批次或定位模板后需要重新选择参考。',
 '异常处理｜若列表出现感叹号，悬停查看原因。先核对模板与覆盖波段，再检查光谱分析页的拟合点。缺谷或定位分歧时请保留空值。',
 '回放按文件名自然排序。播放倍速无法还原真实采样周期。'),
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
 '手动选择｜在监测或回放页下方选择分析指标。点多谷勾选目标轨迹，可设置跟踪排序依据。波长变化取手动参考帧，未设时取首个有谷位的帧。失谷处断开。',
 '拟合工况｜选湿度拟合或温度拟合。实验模式点工况，逐帧填独立记录或导入 CSV，应用前可导出留存。恒定的另一变量也要填写。模拟使用模型设定值。',
 '查看结果｜整批计算，圆点为校正波移，直线为拟合。所选谷中斜率绝对值最大者排首位并加粗。点击彩色谷号查看斜率、截距、拟合优度和残差，导出趋势可存 PNG 或 PDF。',
 '截图为模拟设定。拟合结果不自动写入标定版本，实谱工况仅本次会话有效。'),
('标定与温度补偿','temperature',
 '参数标定｜导入独立标定点或双击编辑系数。核查样品、涂覆状态与单位，填写版本说明，另存版本并应用。离开前保存编辑。',
 '逐帧温度补偿｜先设置参考，再打开温度表。导出模板后按原始文件名填写各帧实际温度（℃），包括参考帧。重新导入并应用，缺失温度留空。',
 '结果留存｜核对参考温度及温差，点击存档。在历史数据中检索并导出快照。重新打开原始数据根目录可载入复算，修改后另行存档。',
 '整批温差填零表示假定等温。没有外部温度记录时请勿补造温度。'),
('全库复核与来源追踪','catalog',
 '实验台账｜检索样品或文件，双击跳转回放。仅在具备独立记录时填写适用性和依据。导入台账时保留原表头、批次、文件名和 SHA256。',
 '全库复核｜点击右上方按钮，可选第五章 manifest.csv，取消选择可跳过对照。指定新的 ZIP 文件名。复核覆盖全部已加载批次，不受当前搜索条件影响。',
 '读取结果｜先看说明，再查逐帧复核表中的同摘要份数、清单组与定位状态。检查同批配对、残差分布和阈值扫描三张表，注意共用参考帧的影响。',
 '内容匹配只证明字节相同。实验日期、样品归属与工况仍需原始记录。'),
('残差与报警','quality',
 '判断输出｜系统设置的报警与解算拦截页可分别限制四谷回代 RMS 和单谷最大绝对残差，单位 pm。超过任一启用上限将拦截数值。零表示关闭。截图为测试示例。',
 '阈值扫描｜以名义系数对同批两法一致的 MI 帧做两两试算。超限率包含超范围对。模拟向每谷分别注入正负 100 pm 偏移，以 10 pm 标准差噪声重复一万次。',
 '识别盲区｜示例 20 pm 门限下，模拟误报率 0.03%，D3 检出率仅 1.45%。请同时核对原谱、拟合和独立参考。报警管理中的确认操作只更新记录状态。',
 '小残差无法排除单谷异常，也不能证明反演结果准确。'),
('演示、报告与备份','demo',
 '模拟演示｜按 F5 自动展示回放与模拟场景，空格暂停，左右键切换，Esc 退出。模拟采集可设置噪声和失谷事件，模型设定值只用于检查流程。',
 '导出｜Ctrl + E 导出整批 CSV，Ctrl + P 生成 PDF。图表可按当前视野导出。材料归档会包含实验台账等元数据，分享前请核查内容。',
 '备份与恢复｜关闭程序后，备份 %LOCALAPPDATA%\\FiberMonitor 下的 records.sqlite3 及原始光谱。恢复前保留旧副本，恢复后重新选择数据根目录并核查历史。',
 '如目录加载失败，请核对四列光谱格式和状态栏。程序可能保留上一批数据。')
]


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
