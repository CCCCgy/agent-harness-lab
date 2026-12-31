from random import Random
from .common import Clock, Gateway, check, pair


def rate(total, cached, double=False):
    return round(100 * cached / (total + double * cached), 1)


def restore(record):
    return () if record.get('cleared') else record['prefix']


def simulate(safe, drift=True):
    clock, rng, main = Clock(), Random(42), Gateway()
    cli_prefix = ('cli',) * 100
    stable_body = ('policy',) * 799
    dynamic_boundary = ('boundary',)
    fixed = cli_prefix + stable_body + dynamic_boundary
    ledger, trace = [], []

    def charge(kind, gateway, tokens):
        n, h = gateway.send(tokens)
        ledger.append(dict(kind=kind, input_tokens=n, cached_read_tokens=h,
                           cost=10*(n-h)+h))

    for i in range(20):
        tail = (clock.tick(), rng.getrandbits(32), f'reminder {i}') + ('context',)*97
        tokens = fixed + tail if safe or not drift else tail + fixed
        charge('main', main, tokens)
        if i == 4:
            trace.append('主轮回执失败 → retry')
            charge('retry', main, tokens)
        if i == 9:
            charge('compact', Gateway(), tokens*2)
            state = {'prefix': main.prefix}
            if safe:
                state = {'cleared': True}
            main = Gateway()
            main.prefix = restore(state)
            ghost = bool(main.prefix)
            trace.append('冷恢复 · ' + ('旧前缀复活' if ghost else '墓碑生效'))
        if i == 15:
            charge('agent', Gateway(), tokens*3)
            trace.append('子代理查询')
    rounds = [r for r in ledger if r['kind']=='main']
    cost = sum(r['cost'] for r in rounds)
    total = sum(r['cost'] for r in ledger)
    warm = fixed + ('a',)*100
    probe = Gateway()
    probe.send(warm)
    n, h = probe.send(fixed + ('b',)*100)
    delivered = int(len(rounds)==20 and any(r['kind']=='retry' for r in ledger))
    # Controlled comparison: reuse a warm prefix but fan out to cold agents.
    cold = 10*n
    hot = 10*(n-h)+h
    fanout = sum(Gateway().send(warm)[0]*10 for _ in range(2))
    check(hot < cold < hot+fanout, 'billing inversion')
    return dict(metrics={'主轮命中 %': rate(sum(r['input_tokens'] for r in rounds),
                                            sum(r['cached_read_tokens'] for r in rounds)),
                         '探针命中 %': rate(n,h,not safe), '主轮成本': cost,
                         '辅助成本': total-cost, '总成本': total,
                         '报表成本': total if safe else cost, '每次合格交付': total/delivered,
                         '幽灵前缀': int(ghost), '对照任务主轮': hot if safe else cold,
                         '对照任务全账': hot+fanout if safe else cold}, trace=trace, ledger=ledger,
                probe=[n,h])


def run():
    rows = pair(simulate)
    b, h = [r['metrics'] for r in rows.values()]
    check(b['探针命中 %']==47.4 and h['探针命中 %']==90 and
          b['主轮命中 %']==0<h['主轮命中 %'] and
          b['幽灵前缀']==1 and not h['幽灵前缀'] and
          b['报表成本']<b['总成本'] and h['报表成本']==h['总成本'], rows)
    return rows

