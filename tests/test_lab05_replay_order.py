import unittest
from harness_lab import lab05_replay_order as lab


class Contrast(unittest.TestCase):
    def test_scenario(self):
        self.assertEqual(set(lab.run()), {'Buggy','Hardened'})

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            lab.ReplaySettleOrder([1,1,2,3,4])

    def test_first_divergence(self):
        for c in lab.run()['Buggy']['cases']:
            self.assertEqual(c['first'], next((i for i,(a,b) in
                enumerate(zip(c['order'],c['actual']),1) if a!=b),None))

