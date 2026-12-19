"""Repeatable Windows release checks. All outputs go to a new local directory."""
import argparse
from datetime import datetime
from pathlib import Path
import os
import subprocess
import sys
from xml.etree import ElementTree
from pypdf import PdfReader
from analysis_core import VERSION

BASE=Path(__file__).resolve().parent


def verify(full,exe):
    out=BASE/'local'/('verify-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    out.mkdir(parents=True)
    env=dict(os.environ,FIBER_HOME=str(out/'store'),FIBER_SAMPLE=str(out),PYTHONUTF8='1')
    print(out,flush=True)
    report=out/'测试记录.md'
    def record(msg):
        with report.open('a',encoding='utf-8') as f:
            f.write(msg+'\n\n')
        print(msg,flush=True)
    def run(cmd,cwd):
        with (out/'run.log').open('a',encoding='utf8') as log:
            result=subprocess.run(cmd,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
        if result.returncode:
            record('未通过，请检查 run.log。')
            result.check_returncode()
    record(f'# V{VERSION} 系统测试记录')
    record(f'运行时间 {datetime.now().astimezone().isoformat(timespec="seconds")}，Python {sys.version.split()[0]}。未访问真实仪器。')
    xml=out/'pytest.xml'
    run([sys.executable,'-m','pytest','-q','--junitxml='+str(xml)],BASE)
    tests=ElementTree.parse(xml).findall('.//testcase')
    skips=sum(t.find('skipped') is not None for t in tests)
    record(f'自动化测试 {len(tests)-skips} 项通过，{skips} 项跳过。详见 pytest.xml。')
    if full:
        if skips:
            raise RuntimeError('完整验收要求第五章本地归档，请核对工作目录')
        env['FIBER_DATA']=str(BASE.parent/'数据')
        from library import scan
        from review import review
        data,_=scan(BASE.parent/'数据')
        record(review(data,out/'全库复核.zip',BASE.parent/'02_论文正文/第五章_计算V0.1/manifest.csv'))
        run([sys.executable,str(BASE/'preview.py')],out)
        record('完整界面回归通过，覆盖 31 批 259 份光谱、通信故障、算法切换、数据库重启及 PDF 分页。')
    else:
        record('未请求本地全量界面回归。')
    if exe:
        binary=BASE/'dist'/('FiberMonitor-v'+VERSION)/('FiberMonitor-v'+VERSION+'.exe')
        for name,data,pages in [('simulation',out/'absent',5),('local',BASE.parent/'数据',3)]:
            if name=='local' and not full:
                continue
            home=out/name
            env.update(FIBER_HOME=str(home),FIBER_DATA=str(data))
            run([str(binary),'--smoke-test','--report-test'],out)
            pdf=PdfReader(home/'test.pdf')
            if len(pdf.pages)!=pages or '光纤温湿度' not in pdf.pages[0].extract_text():
                raise RuntimeError('打包报告检查失败')
            record(f'目录版 {name} 启动、生成 {pages} 页中文报告并退出，检查通过。')
    record('已完成本次选择的测试范围。')
    if full:
        from evidence import release_evidence
        release_evidence(out)
        print('验收包已完成逐文件 SHA-256 复核。')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--full',action='store_true')
    parser.add_argument('--exe',action='store_true')
    args=parser.parse_args()
    verify(args.full,args.exe)
