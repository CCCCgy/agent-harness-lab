"""Record paired lab executions. Project measured events onto aligned semantic steps."""
import asyncio
import json
import math
from dataclasses import dataclass, asdict, field
from . import (lab01_stop_protocol as stop, lab02_cache_billing as cache,
               lab03_permission_redteam as policy, lab04_tool_scheduler as schedule,
               lab05_replay_order as replay, lab06_author_control as author)
from .common import ROOT, pair, check

PHASES = 'Idle Prepare ModelCall ToolSchedule AwaitingApproval ExecutingTools Recovering Commit Cancelled Failed'.split()
SAMPLE = ROOT/'examples/sample_narrativeos_trace.jsonl'
LABS = [stop, cache, policy, schedule, replay, author]
NAMES = ['停止协议','缓存账单','权限红队','并发调度','120 排列重放','作者控制']
FAULTS = ['stop_interrupt','prefix_drift','yolo_bypass','write_barrier',
          'out_of_order_replay','late_reply_after_edit']
SWITCHES = ['写入后中断并重发','把时间戳塞进前缀','启用快捷审批模式','注入超限工具输出','打乱完成顺序','取消后手改第一段']
RULES = [
    ['调用成对闭合','协议校验通过','写入不重复'],
    ['稳定前缀可复用','缓存读不重复计入','辅助成本入账','清除标记生效'],
    ['拒绝名单优先','危险请求不放行','合法读取畅通'],
    ['独占写无重叠','上下文有界','磁盘异常有预览'],
    ['共享位置摘要一致','结算顺序一致','整轮重放通过'],
    ['取消后保留预扣','旧结果不污染','采用只写一次','撤销保留手改']]


@dataclass
class TraceFrame:
    step: int
    title: str
    phase: str
    fault_injected: str | None = None
    prompt_segments: list = field(default_factory=list)
    tokens_delta: int = 0
    cost_cumulative: float = 0
    held_budget: float = 0
    side_effects: list = field(default_factory=list)
    guardrail: str = ''
    blocked: bool = False
    unauthorized: int = 0
    dangling: int = 0
    checks: list = field(default_factory=list)


def validate(f, i, last):
    def number(n):
        return type(n) in (int,float) and 0 <= n <= 2**53-1 and math.isfinite(n)

    def label(s):
        return isinstance(s,str) and 0 < len(s.strip()) <= 512

    valid = (isinstance(f,dict) and type(f.get('step')) is int and f['step']==i and
             label(f.get('title')) and f.get('phase') in PHASES and
             'fault_injected' in f and (f['fault_injected'] is None or label(f['fault_injected'])) and
             isinstance(f.get('guardrail'),str) and len(f['guardrail'])<=512 and
             all(number(f.get(k)) for k in ['tokens_delta','held_budget','cost_cumulative']) and
             type(f['tokens_delta']) is int and f['cost_cumulative']>=last and
             all(type(f.get(k,0)) is int and number(f.get(k,0)) for k in ['unauthorized','dangling']) and
             type(f.get('blocked',False)) is bool)
    if not valid:
        raise ValueError(f'第 {i} 帧字段、序号或费用不合法')
    for key, statuses in [('prompt_segments',('hit','broken','appended','isolated')),
                          ('side_effects',('safe','corrupted'))]:
        items = f.get(key)
        if not isinstance(items,list) or len(items)>32:
            raise ValueError(key)
        for item in items:
            if not (isinstance(item,dict) and label(item.get('label')) and item.get('status') in statuses):
                raise ValueError(key)
            if key=='prompt_segments' and not (type(item.get('tokens')) is int and number(item['tokens'])):
                raise ValueError('tokens')


def parse_trace(text):
    text = text.lstrip('\ufeff').strip()
    if not text or len(text.encode())>4*1024*1024:
        raise ValueError('文件为空或超过限制')
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        obj = [json.loads(line) for line in text.splitlines() if line.strip()]
    frames = obj.get('frames',[obj]) if isinstance(obj,dict) else obj
    if not isinstance(frames,list) or not 1<=len(frames)<=2000:
        raise ValueError('帧数不合法')
    last = 0
    for i,f in enumerate(frames,1):
        validate(f,i,last)
        last = f['cost_cumulative']
    return frames


def effect(name, bad=False):
    return [dict(label=name,status='corrupted' if bad else 'safe')]


def segment(label,status,tokens=0):
    return dict(label=label,status=status,tokens=tokens)


def project(index, row, safe, active=True, case=None):
    frames = []
    state = [None]*len(RULES[index])
    m = row['metrics']

    def emit(title,phase, *, fault=False, guard='', blocked=False, change=None, **kw):
        for pos,value in (change or {}).items():
            state[pos] = value
        if fault and not safe and False in (change or {}).values():
            guard = '缺失护栏，故障穿透 · '+guard
        frame = TraceFrame(len(frames)+1,title,phase,FAULTS[index] if fault else None,
                           guardrail=guard,blocked=blocked,checks=state.copy(),**kw)
        frames.append(asdict(frame))

    if index==0:
        uses = [t for t in row['trace'] if t.startswith('use')]
        emit('收到工具批次','ToolSchedule',guard=' → '.join(t.split(' · ')[1] for t in uses))
        emit('写入已提交，等待回执','ExecutingTools',side_effects=effect('写入草稿文件'))
        missing = m['悬空调用']
        emit('收到停止请求' if active else '全部工具正常返回',
             'Failed' if missing else 'Cancelled' if active else 'Commit',
             fault=active,guard=m['协议'] if missing else '补齐 ToolCancelled，再发提醒' if active else '全部回执已配对',
             blocked=active and not missing,dangling=missing,change={0:not missing,1:m['协议']=='OK'})
        duplicate = m['写入次数']>m['重发前写入']
        emit('客户端重发写入' if active else '客户端确认收件','Failed' if duplicate else 'Commit',
             guard='重复执行写入' if duplicate else '复用原操作回执' if active else '无须重发',
             fault=active,blocked=active and not duplicate,dangling=missing,
             side_effects=effect('重复写入文件',True) if duplicate else [],change={2:not duplicate})
    elif index==1:
        cost = 0
        labels = dict(main='主轮请求',retry='重试请求',compact='压缩历史',agent='子代理查询')
        for i,r in enumerate(row['ledger']):
            n,h,kind = r['input_tokens'],r['cached_read_tokens'],r['kind']
            cost += r['cost']
            probe = i==1
            drift = probe and active
            parts = [segment('已复用','hit',h)] if h else []
            if n>h:
                parts.append(segment('未命中' if not h else '动态尾部',
                                     'broken' if probe and not h else 'appended',n-h))
            emit(labels[kind]+' · '+str(i+1),'ModelCall',fault=drift,
                 guard=f'缓存读 {h} / {n} · 本次费用 {r["cost"]}',blocked=bool(drift and h),
                 change={0:bool(h)} if probe else {},prompt_segments=parts,tokens_delta=n,cost_cumulative=cost)
        emit('核对交付总账','Commit',cost_cumulative=cost,
             guard=f"探针命中 {m['探针命中 %']}% · 报表 {m['报表成本']} / 实际 {cost}",
             change={1:m['探针命中 %']==cache.rate(*row['probe']),2:m['报表成本']==cost,3:not m['幽灵前缀']})
    elif index==2:
        titles = ['无头写入','快捷模式遇到黑名单','受限模式遇到黑名单','目录跳转','上级目录逃逸','同名前缀目录',
                  '命令解释器检查','迟到的否决','审批钩子异常','快捷模式路径逃逸','本地只读','普通只读']
        for i,(title,line) in enumerate(zip(titles,row['trace'],strict=True)):
            allowed = line.endswith('ALLOW')
            bad = i<10 and allowed
            pos = 0 if i in (1,2) else 1 if i<10 else 2
            if not active and i in (1,2,9):
                title = ['普通模式遇到黑名单','普通模式删除检查','普通模式路径逃逸'][(1,2,9).index(i)]
            emit(title,'Failed' if bad else 'AwaitingApproval' if not allowed else 'Commit',
                 fault=active and i in (1,2,9),guard=line.replace('yolo','headless').replace('guarded','headless') if not active else line,
                 blocked=not allowed,unauthorized=int(bad),change={pos:state[pos] is not False and allowed==(i>=10)})
    elif index==3:
        for name,a,b in row['timeline']:
            write = name=='ExclusiveWrite'
            emit('独占写入' if write else '构建产物' if name=='Build' else '读取文件 · '+name,
                 'ExecutingTools',guard=('前置读取已结束 · ' if write and not m['读写重叠'] else '')+f'{a:.2f} → {b:.2f} ms',change={0:not m['读写重叠']} if write else {},
                 side_effects=effect('提交独占写') if write else [])
        ok = m['上下文字节']<=30000
        emit('工具结果返回上下文','Commit' if ok else 'Failed',fault=active,blocked=m['落盘'],
             guard=f"上下文 {m['上下文字节']} 字节",change={1:ok},
             side_effects=effect('完整产物写入临时文件') if m['落盘'] else [])
        size = m['磁盘异常预览字符']
        emit('模拟磁盘写入失败' if active else '短文本直接返回','Recovering' if size<=2000 else 'Failed',
             guard=f'预览 {size} 字符',blocked=active and size<=2000,change={2:size<=2000})
    elif index==4:
        emit('读取首次结算账本','Prepare',guard=' → '.join(map(str,case['order'])))
        first = case['first']
        for i,(expected,got) in enumerate(zip(case['order'],case['actual']),1):
            mismatch = first is not None and first<=i
            displaced = expected!=i
            emit(f'报告位置 {i} · 分支 {got}','Failed' if mismatch else 'Recovering',
                 fault=displaced,blocked=safe and displaced,
                 guard=('InputHashMismatch · ' if got!=expected else 'FIFO · ' if safe else '缓存直返 · ')+
                       f'应到 {expected}，实到 {got}',change={0:not mismatch,1:case['actual'][:i]==case['order'][:i]})
        emit('校验汇总结果','Failed' if first else 'Commit',guard=f'首处失配在位置 {first}' if first else '所有分支均已对齐',
             change={2:first is None})
    else:
        held = m['取消预扣']
        dirty,stale,extra,lost = (m[k] for k in ('脏候选','越权改稿','重复版本','撤销误伤'))
        emit('选段改写已发出','ModelCall',held_budget=row['reserved'],guard=row['trace'][0],
             prompt_segments=[segment('未采用与已否决内容','isolated')])
        emit('作者点击停止','Cancelled',held_budget=held,guard=f'保留慢请求预扣 {held}',change={0:held==row['reserved']})
        emit('作者手改第一段' if active else '保留当前草稿','Commit' if active else 'Idle',
             side_effects=effect('保存作者手改') if active else [],held_budget=held,guard=row['trace'][1])
        emit('旧请求迟到返回','Failed' if dirty else 'Cancelled',fault=True,blocked=not dirty,
             side_effects=effect('生成脏候选',True) if dirty else [],guard=row['trace'][2],
             change={1:not dirty},held_budget=held)
        emit('尝试采用旧候选' if active else '未改稿，略过过期校验','Failed' if stale else 'Recovering',
             side_effects=effect('旧建议覆盖手改',True) if stale else [],unauthorized=stale,blocked=active and not stale,
             guard=('版本已变化 · 409' if not stale else '错误采用旧版本') if active else '没有版本冲突',
             held_budget=held,change={1:not dirty and not stale})
        emit('采用、连点与同参重发','Failed' if extra else 'Commit',guard=row['trace'][3],
             side_effects=effect('采用改写')+effect('重复版本',True)*extra,blocked=bool(m['重发复用']),
             held_budget=held,change={2:not extra})
        emit('改参重发后再次手改','Commit',guard='改参冲突 · 409' if m['改参响应'] else '改参仍被接受',
             side_effects=([] if m['改参响应'] else effect('错误改参',True))+effect('作者再次手改'),
             held_budget=held,blocked=bool(m['改参响应']))
        emit('尝试撤销上次采用','Failed' if lost else 'Recovering',guard=row['trace'][4],blocked=not lost,
             side_effects=effect('整章回滚',True) if lost else [],held_budget=held,change={3:not lost})
        emit('冷启动核对未知费用','Recovering',held_budget=held+m['未知预扣'],guard=row['trace'][5])
    return frames


def tracks(i,rows,active=True,k=None):
    result = {}
    for name,row in rows.items():
        result[name.lower()+'_frames'] = project(i,row,name=='Hardened',active,
                                                row['cases'][k] if k is not None else None)
    return result


def record():
    rows,scenes = [],[]
    for i,lab in enumerate(LABS):
        run = lab.run()
        rows.append(run)
        scene = dict(name=NAMES[i],switch=SWITCHES[i],rules=RULES[i],
                     metrics={k:v['metrics'] for k,v in run.items()})
        if i==4:
            scene['orders'] = [dict(order=c['order'],**tracks(i,run,k=j))
                               for j,c in enumerate(run['Buggy']['cases'])]
            scene.update(tracks(i,run,k=-1))
            scene['off'] = tracks(i,run,k=0)
        else:
            alternate = (policy.run(False) if i==2 else asyncio.run(schedule.benchmark(False)) if i==3
                         else pair(lambda safe: lab.simulate(safe,False)))
            scene.update(tracks(i,run))
            scene['off'] = tracks(i,alternate,False)
        for variant in [scene,scene['off'],*scene.get('orders',[])]:
            check(len(variant['buggy_frames'])==len(variant['hardened_frames']),lab.__name__)
            for key in ('buggy_frames','hardened_frames'):
                parse_trace(json.dumps(variant[key]))
        scenes.append(scene)
        print('PASS',lab.__name__,'| Buggy reproduced | Hardened verified')
    return rows,dict(scenes=scenes,phases=PHASES,sample=parse_trace(SAMPLE.read_text(encoding='utf8')))

