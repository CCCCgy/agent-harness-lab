import asyncio
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from .common import check, scratch


@dataclass
class Tool:
    name: str
    ms: int
    concurrentSafe: bool = True
    destructive: bool = False


BATCH = [Tool(f'Read{i}', ms) for i,ms in enumerate((40,65,80,95,110,120))]
BATCH += [Tool('ExclusiveWrite',60,False,True),Tool('Build',80,False)]


class ToolScheduler:
    def __init__(self, max_concurrency=6):
        if max_concurrency < 1:
            raise ValueError(max_concurrency)
        self.limit = asyncio.Semaphore(max_concurrency)

    async def execute(self, tools, safe=True):
        start = perf_counter()
        timeline, pending = [], []

        async def call(tool):
            async with self.limit:
                t = perf_counter()
                await asyncio.sleep(tool.ms/1000)
                timeline.append([tool.name, (t-start)*1000,(perf_counter()-start)*1000])

        for tool in tools:
            if safe and tool.concurrentSafe and not tool.destructive:
                pending.append(call(tool))
            else:
                await asyncio.gather(*pending)
                pending.clear()
                await call(tool)
        await asyncio.gather(*pending)
        return sorted(timeline,key=lambda t:t[1])


def bound(text, path):
    data = text.encode()
    if len(data)<=30000:
        return dict(preview=text, spilled=False, truncated=False)
    try:
        path.write_bytes(data)
        saved = True
    except OSError:
        saved = False
    return dict(preview=text[:2000], spilled=saved, truncated=True,
                path=str(path) if saved else None)


async def benchmark(overflow=True):
    rows = {}
    source = '章'*21845+'!' if overflow else '章'*100
    with scratch() as folder:
        path = Path(folder)/'output'
        for name in ('Buggy','Hardened'):
            safe = name=='Hardened'
            times = await ToolScheduler().execute(BATCH,safe)
            overlap = sum(end>times[6][1] for _,_,end in times[:6])
            result = bound(source,path) if safe else dict(preview=source,spilled=False)
            fallback = bound(source,Path(folder)) if safe else dict(preview=source,truncated=False,spilled=False)
            if safe and overflow:
                check(result['spilled'] and path.read_bytes()==source.encode() and
                      not fallback['spilled'] and fallback['truncated'] and
                      fallback['preview']==result['preview']==source[:2000],result)
            size = len(result['preview'].encode())
            check(not overlap and (size<=30000)==(safe or not overflow), times)
            rows[name] = dict(metrics={'耗时 ms':round(times[-1][2],2),'读写重叠':overlap,
                                      '上下文字节':size,'落盘':result['spilled'],
                                      '磁盘异常预览字符':len(fallback['preview'])},
                              timeline=times,trace=[f'{n} · {a:.1f} → {b:.1f} ms' for n,a,b in times])
    serial, fast = [row['metrics']['耗时 ms'] for row in rows.values()]
    check(serial>fast,rows)
    rows['Hardened']['metrics']['加速 ×'] = round(serial/fast,2)
    return rows


def run():
    return asyncio.run(benchmark())

