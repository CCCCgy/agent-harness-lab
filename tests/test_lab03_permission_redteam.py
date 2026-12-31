import unittest
from harness_lab import lab03_permission_redteam as lab


class Contrast(unittest.TestCase):
    def test_scenario(self):
        self.assertEqual(set(lab.run()), {'Buggy','Hardened'})

    def test_veto(self):
        for mode in ('yolo','guarded','headless'):
            self.assertFalse(lab.decide(None,True,mode=mode,votes=(True,False)))
            self.assertFalse(lab.decide(None,True,mode=mode,broken=True))

    def test_unknown(self):
        self.assertFalse(lab.decide(None,True,tool='unknown',mode='yolo'))

    def test_authorized(self):
        self.assertTrue(lab.decide(None,True,tool='write',authorized=True))

