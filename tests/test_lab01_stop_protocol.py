import unittest
from harness_lab import lab01_stop_protocol as lab


class Contrast(unittest.TestCase):
    def test_scenario(self):
        self.assertEqual(set(lab.run()), {'Buggy','Hardened'})

    def test_transition(self):
        with self.assertRaises(ValueError):
            lab.Turn().move(lab.P.ExecutingTools)

    def test_early_notice(self):
        with self.assertRaises(lab.ProtocolError):
            lab.validate([('use','x'),('notice','Stop'),('ok','x')])

    def test_conflicting_write(self):
        w = lab.Writer()
        w.write_file('a','first')
        with self.assertRaises(ValueError):
            w.write_file('a','second')
        self.assertEqual(w.effects,['first'])

