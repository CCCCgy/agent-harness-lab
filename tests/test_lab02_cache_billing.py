import unittest
from harness_lab import lab02_cache_billing as lab


class Contrast(unittest.TestCase):
    def test_scenario(self):
        self.assertEqual(set(lab.run()), {'Buggy','Hardened'})

    def test_inclusive_input(self):
        self.assertEqual(lab.rate(1000,900),90)
        self.assertEqual(lab.rate(1000,900,True),47.4)

    def test_restore(self):
        self.assertFalse(lab.restore(dict(prefix=('stale',),cleared=True)))

    def test_costs(self):
        for row in lab.run().values():
            costs = row['ledger']
            self.assertEqual(len(costs),23)
            self.assertEqual(sum(r['cost'] for r in costs),row['metrics']['总成本'])

