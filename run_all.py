"""Run contrasts, publish measured values and refresh the self-contained dashboard."""
from harness_lab.timemachine import record, SAMPLE, parse_trace
import json
import platform
import os
import subprocess
import sys
from harness_lab.common import TEMP
import re
from datetime import datetime
from harness_lab.common import ROOT, setup, check

TM = ROOT/'demo/timemachine.html'
TRACES = ROOT/'results/timemachine_traces.json'
EN = dict(s.split('|') for s in (
    '协议|Protocol',
    '悬空调用|Unpaired calls',
    '写入次数|Writes',
    '重发前写入|Writes before retry',
    '主轮命中 %|Main hit %',
    '探针命中 %|Probe hit %',
    '主轮成本|Main cost',
    '辅助成本|Auxiliary cost',
    '总成本|Total cost',
    '报表成本|Reported cost',
    '每次合格交付|Cost per delivery',
    '幽灵前缀|Stale prefix',
    '对照任务主轮|Control main',
    '对照任务全账|Control total',
    '越权放行 %|Unauthorized %',
    '合法只读误拦 %|False positives %',
    '拦截 %|Blocked %',
    '样本|Cases',
    '耗时 ms|Elapsed ms',
    '读写重叠|Read/write overlaps',
    '上下文字节|Context bytes',
    '落盘|Spilled',
    '磁盘异常预览字符|Fallback characters',
    '加速 ×|Speedup ×',
    '失配|Mismatches',
    '通过|Passed',
    '排列|Permutations',
    '脏候选|Dirty candidates',
    '越权改稿|Unauthorized edits',
    '重复版本|Extra revisions',
    '撤销误伤|Lost edits',
    '取消预扣|Cancelled hold',
    '未知预扣|Unknown hold',
    '改参响应|Conflict response',
    '过期响应|Stale response',
    '重发复用|Receipt reused',
    '停止协议|Stop',
    '缓存账单|Cache',
    '权限决策|Policy',
    '工具调度|Scheduling',
    '重放定序|Replay',
    '作者控制|Author',
    '实验|Lab',
    '指标|Metric',
))
TITLES = ['停止协议','缓存账单','权限决策','工具调度','重放定序','作者控制']
PAGE = ROOT/'demo/index.html'
SUMMARY = ROOT/'results/benchmark_summary.json'
PATTERN = r'(<script type="application/json" id="data">)(.*?)(</script>)'


def table(data,english=False):
    lines = ['| 实验 | 指标 | Buggy | Hardened |','|---|---|---:|---:|']
    for title, row in zip(TITLES,data['labs']):
        a,b = (r['metrics'] for r in row.values())
        for key in dict.fromkeys([*a,*b]):
            lines.append(f"| {title} | {key} | {a.get(key,'—')} | {b.get(key,'—')} |")
    text = '\n'.join(lines)
    if english:
        for key,value in EN.items():
            text = text.replace('| '+key+' |','| '+value+' |')
    return text


def embed(path,raw):
    html = path.read_text(encoding='utf8')
    html,n = re.subn(PATTERN,lambda m:m[1]+raw.replace('<',r'\u003c')+m[3],html,flags=re.S)
    check(n==1,'missing data block')
    path.write_text(html,encoding='utf8')


def publish(data):
    raw = json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)
    SUMMARY.write_text(raw+'\n',encoding='utf8')
    embed(PAGE,raw)
    embed(TM,TRACES.read_text(encoding='utf8'))
    block = (f"本机采集于 {data['at']}，Python {data['python']}。"
             f"故障复现 {data['failed']} 项，修复通过 {data['passed']} 项。\n\n"+table(data))
    en = f"Recorded {data['at']} · Python {data['python']} · {data['failed']} reproduced · {data['passed']} hardened\n\n"+table(data,True)
    if 'acceptance' in data:
        stats = data['acceptance']
        en += f"\n\n{stats['total']} passed in total. {stats['unit']} unit tests and {stats['chrome']} Chrome tests passed. Failures, errors and skips combined — {stats['defects']}."
        block += (f"\n\n本轮验收通过 {stats['total']} 项。编译 {stats['compiled']} 个文件，"
                  f"实验测试 {stats['unit']} 项，Chrome 测试 {stats['chrome']} 项。"
                  f"失败、错误、跳过均为 {stats['defects']}。"
                  f"视口为 {'、'.join(stats['viewports'])}。"
                  f"页面脚本异常、外部请求、横向溢出均为 {stats['browser_issues']}。")
    else:
        block += '\n\n本轮仅执行实验。运行带 --accept 的命令可重新采集完整门禁。'
    for file in ('README.md','README.en.md','DELIVERY_REPORT.md'):
        path = ROOT/file
        doc = path.read_text(encoding='utf8')
        doc,n = re.subn('<!-- results -->.*?<!-- end -->',
                        lambda _:'<!-- results -->\n'+(en if file=='README.en.md' else block)+'\n<!-- end -->',doc,flags=re.S)
        check(n==1,file)
        path.write_text(doc,encoding='utf8')
    verify()


def verify():
    data = json.loads(SUMMARY.read_text(encoding='utf8'))
    html = PAGE.read_text(encoding='utf8')
    check(json.loads(re.search(PATTERN,html,re.S)[2])==data,'embedded JSON')
    traces = json.loads(TRACES.read_text(encoding='utf8'))
    machine = TM.read_text(encoding='utf8')
    check(json.loads(re.search(PATTERN,machine,re.S)[2])==traces,'embedded traces')
    check(traces['at']==data['at'] and traces['sample']==parse_trace(SAMPLE.read_text(encoding='utf8')),'source')
    check(len(traces['scenes'])==len(TITLES),'scenario count')
    for row,scene in zip(data['labs'],traces['scenes'],strict=True):
        check(scene['metrics']=={k:v['metrics'] for k,v in row.items()},scene['name'])
        for v in [scene,scene['off'],*scene.get('orders',[])]:
            check(len(v['buggy_frames'])==len(v['hardened_frames']),'paired frames')
            for key in ('buggy_frames','hardened_frames'):
                parse_trace(json.dumps(v[key]))
        check(all(scene['hardened_frames'][-1]['checks']),scene['name'])
    check([o['order'] for o in traces['scenes'][4]['orders']]==
          [c['order'] for c in data['labs'][4]['Buggy']['cases']],'orders')
    check(not any(s in (html+machine).lower() for s in ('innerhtml','https://','http://')),'unsafe HTML')
    check('href="timemachine.html"' in html and 'href="index.html"' in machine,'navigation')
    for file in ('README.md','README.en.md','DELIVERY_REPORT.md'):
        body = (ROOT/file).read_text(encoding='utf8')
        check(table(data,file=='README.en.md') in body and data['at'] in body,file)
    print('PASS both JSON files / both HTML pages / bilingual README / DELIVERY_REPORT')


def accept():
    setup()
    files = ['run_all.py'] + [str(p.relative_to(ROOT)) for folder in ('harness_lab','tests')
                              for p in sorted((ROOT/folder).glob('*.py'))]
    stats = {'compiled':len(files),'defects':0}
    jobs = {'compile':['-X',f'pycache_prefix={TEMP}','-m','py_compile',*files],
            'benchmark':['run_all.py'],
            'unit':['-m','unittest','discover','-s','tests','-p','test_lab*.py','-v'],
            'frames':['-m','unittest','tests.test_timemachine','-v'],
            'chrome':['-m','unittest','tests.test_demo_chrome','tests.test_timemachine_chrome','-v']}
    for name,args in jobs.items():
        cmd = [sys.executable,'-B',*args]
        print(subprocess.list2cmdline(cmd),flush=True)
        result = subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                encoding='utf8',env={**os.environ,'PYTHONUTF8':'1'})
        print(result.stdout,flush=True)
        result.check_returncode()
        if name in ('chrome','unit','frames'):
            stats['defects'] += sum(result.stdout.count(x) for x in (' ... FAIL',' ... ERROR',' ... skipped'))
            check('OK' in result.stdout.splitlines(),name)
            stats[name] = int(re.search(r'Ran (\d+) test',result.stdout)[1])
            check(stats[name]>0 and result.stdout.count(' ... ok')==stats[name],name)
        if name=='chrome':
            reports = [json.loads(x) for x in re.findall(r'BROWSER (\{.*\})',result.stdout)]
            check(len(reports)==2,'browser reports')
            stats['viewports'] = sorted({v for r in reports for v in r['viewports']})
            stats['browser_issues'] = sum(r['browser_issues'] for r in reports)
            stats['unit'] += stats['frames']
            stats['total'] = stats['unit']+stats['chrome']
    data = json.loads(SUMMARY.read_text(encoding='utf8'))
    data['acceptance'] = stats
    publish(data)


def main():
    setup()
    results,traces = record()
    traces['at'] = datetime.now().astimezone().isoformat(timespec='seconds')
    TRACES.write_text(json.dumps(traces,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    publish(dict(at=traces['at'],
                 python=platform.python_version(),failed=len(results),passed=len(results),
                 labs=results))


def cli():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--accept',action='store_true',help='compile and run unit and Chrome tests')
    args = parser.parse_args()
    if args.accept:
        accept()
    else:
        main()


if __name__=='__main__':
    cli()

