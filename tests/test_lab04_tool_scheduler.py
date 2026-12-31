import unittest
from harness_lab import lab04_tool_scheduler as lab


class Contrast(unittest.TestCase):
    def test_scenario(self):
        self.assertEqual(set(lab.run()), {'Buggy','Hardened'})

    def test_boundary(self):
        with lab.scratch() as tmp:
            p = lab.Path(tmp)/'data'
            self.assertFalse(lab.bound('书'*10000,p)['truncated'])
            self.assertEqual(lab.bound('书'*10001,p)['preview'],'书'*2000)

    def test_limit(self):
        async def probe():
            return await lab.ToolScheduler(1).execute(lab.BATCH[:2])
        a,b = lab.asyncio.run(probe())
        self.assertLessEqual(a[2],b[1])

    def test_destructive(self):
        tools = [lab.Tool('read',10),lab.Tool('remove',10,True,True),lab.Tool('end',10)]
        async def probe():
            return await lab.ToolScheduler().execute(tools)
        a,b,c = lab.asyncio.run(probe())
        self.assertTrue(a[2]<=b[1]<b[2]<=c[1])

