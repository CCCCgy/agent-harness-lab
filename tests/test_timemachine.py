import json
import unittest
from harness_lab import timemachine as tm


class Recorder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows,recording = tm.record()
        cls.scenes = recording['scenes']

    def test_coverage(self):
        self.assertEqual(len(self.scenes),6)
        for i,s in enumerate(self.scenes):
            self.assertEqual(s['metrics'],{k:r['metrics'] for k,r in self.rows[i].items()})
            self.assertEqual(len(s['buggy_frames']),len(s['hardened_frames']))
            self.assertTrue(any(f['fault_injected']==tm.FAULTS[i] for f in s['buggy_frames']))
            self.assertTrue(any(f['blocked'] for f in s['hardened_frames']))
            self.assertIn(False,s['buggy_frames'][-1]['checks'])
            self.assertTrue(all(s['hardened_frames'][-1]['checks']))
            self.assertNotEqual(s['off']['buggy_frames'],s['buggy_frames'])

    def test_stop_receipt(self):
        for key,name in [('buggy_frames','Buggy'),('hardened_frames','Hardened')]:
            path = self.scenes[0][key]
            metrics = self.rows[0][name]['metrics']
            self.assertEqual(sum(len(f['side_effects']) for f in path),metrics['写入次数'])
            self.assertEqual(path[-1]['dangling'],metrics['悬空调用'])

    def test_accounting(self):
        for key,name in [('buggy_frames','Buggy'),('hardened_frames','Hardened')]:
            cost = 0
            for f,r in zip(self.scenes[1][key][:-1],self.rows[1][name]['ledger'],strict=True):
                cost += r['cost']
                self.assertEqual(f['cost_cumulative'],cost)
                self.assertEqual(sum(p['tokens'] for p in f['prompt_segments']),r['input_tokens'])
        self.assertLess(self.scenes[1]['off']['buggy_frames'][-1]['cost_cumulative'],
                        self.scenes[1]['buggy_frames'][-1]['cost_cumulative'])

    def test_policy(self):
        scene = self.scenes[2]
        self.assertEqual(sum(f['unauthorized'] for f in scene['buggy_frames']),10)
        self.assertEqual(sum(f['unauthorized'] for f in scene['hardened_frames']),0)

    def test_replay(self):
        orders = self.scenes[4]['orders']
        self.assertEqual(len({tuple(v['order']) for v in orders}),120)
        for v,case in zip(orders,self.rows[4]['Buggy']['cases'],strict=True):
            self.assertEqual(v['order'],case['order'])
            first = next((f['step']-1 for f in v['buggy_frames'] if f['phase']=='Failed'),None)
            self.assertEqual(first,case['first'])
            self.assertTrue(all(v['hardened_frames'][-1]['checks']))

    def test_no_edit_branch(self):
        s = self.scenes[5]
        for key in ('buggy_frames','hardened_frames'):
            self.assertFalse(s['off'][key][2]['side_effects'])
            self.assertTrue(s[key][2]['side_effects'])
            self.assertEqual(s['off'][key][-1]['phase'],'Recovering')
        self.assertEqual(s['hardened_frames'][-1]['held_budget'],20)


class Import(unittest.TestCase):
    def setUp(self):
        self.sample = tm.SAMPLE.read_text(encoding='utf8')
        self.frames = tm.parse_trace(self.sample)

    def test_roundtrip(self):
        for obj in [self.frames,{'frames':self.frames}]:
            self.assertEqual(tm.parse_trace(json.dumps(obj)),self.frames)
        self.assertEqual(tm.parse_trace('\ufeff'+self.sample),self.frames)
        self.assertEqual(self.frames[-1]['phase'],'Commit')

    def test_bad_fields(self):
        for patch in [dict(step=True),dict(title=' '),dict(phase='Unknown'),dict(tokens_delta=-1),
                      dict(held_budget=float('nan')),dict(fault_injected={}),dict(blocked=1),
                      dict(side_effects=[{'label':'x','status':'unsafe'}]),
                      dict(prompt_segments=[{'label':'x','status':'hit','tokens':-1}])]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                tm.parse_trace(json.dumps(self.frames[0]|patch))

    def test_reject_broken_input(self):
        for raw in ['[]','{}','null','',self.sample+'\n{','[1]','x'*4200000,
                    json.dumps([self.frames[0]]*2001)]:
            with self.assertRaises(ValueError):
                tm.parse_trace(raw)

    def test_decreasing_cost(self):
        with self.assertRaises(ValueError):
            tm.parse_trace(json.dumps([self.frames[0]|{'cost_cumulative':42},self.frames[1]]))

