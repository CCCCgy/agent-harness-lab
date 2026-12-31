import asyncio
from itertools import permutations
import json
from pathlib import Path
from .common import check, digest, scratch

IDS = tuple(range(1,6))


class InputHashMismatch(Exception):
    pass


class ReplaySettleOrder:
    def __init__(self, order):
        if sorted(order)!=list(IDS):
            raise ValueError(order)
        self.loop = asyncio.get_running_loop()
        self.gates = {i:self.loop.create_future() for i in order}

    def release(self):
        for gate in self.gates.values():
            self.loop.call_soon(gate.set_result, None)


async def workflow(order, recorded=None, safe=True):
    gate = ReplaySettleOrder(order) if safe else None
    reports = []

    def report(ordinal, payload_hash):
        if recorded and recorded[ordinal]['input_hash'] != payload_hash:
            raise InputHashMismatch(ordinal+1)

    async def branch(i):
        if gate:
            await gate.gates[i]
        payload = digest(f'branch {i}')
        ordinal = len(reports)
        reports.append(dict(branch=i, input_hash=payload, settle_order=ordinal))
        report(ordinal, payload)

    tasks = [asyncio.create_task(branch(i)) for i in IDS]
    if gate:
        gate.release()
    outcomes = await asyncio.gather(*tasks,return_exceptions=True)
    errors = []
    for e in outcomes:
        if isinstance(e, InputHashMismatch):
            errors.append(e.args[0])
        elif isinstance(e, BaseException):
            raise e
    return reports, min(errors,default=None)


async def benchmark():
    rows = {}
    with scratch() as folder:
        path = Path(folder)/'journal.json'
        logs = []
        for order in permutations(IDS):
            log, _ = await workflow(order)
            check(tuple(r['branch'] for r in log)==order,log)
            logs.append(log)
        path.write_text(json.dumps(logs))
        del logs
        for name in ('Buggy','Hardened'):
            cases = []
            for log in json.loads(path.read_text()):
                order = [r['branch'] for r in sorted(log,key=lambda r:r['settle_order'])]
                actual, first = await workflow(order,log,name=='Hardened')
                check((first is None)==(actual==log),actual)
                cases.append(dict(order=order,actual=[r['branch'] for r in actual],first=first))
            failures = sum(c['first'] is not None for c in cases)
            check(failures==(119 if name=='Buggy' else 0),failures)
            rows[name] = dict(metrics={'失配':failures,'通过':len(cases)-failures,
                                      '排列':len(cases)},cases=cases,
                              trace=['录制 '+str(cases[-1]['order']), '重放 '+str(cases[-1]['actual']),
                                     'InputHashMismatch' if failures else 'FIFO · OK'])
        rows['Hardened']['journal'] = json.loads(path.read_text())
    return rows


def run():
    return asyncio.run(benchmark())

