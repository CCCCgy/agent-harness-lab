import unittest
from harness_lab import lab06_author_control as lab


class Contrast(unittest.TestCase):
    def test_scenario(self):
        self.assertEqual(set(lab.run()), {'Buggy','Hardened'})

    def setUp(self):
        folder = lab.scratch()
        self.addCleanup(folder.cleanup)
        self.s = lab.Store(lab.Path(folder.name)/'test.db')
        self.addCleanup(self.s.db.close)

    def test_immutable(self):
        for sql in ["DELETE FROM revisions","UPDATE revisions SET body='x'"]:
            with self.assertRaises(lab.sqlite3.IntegrityError):
                self.s.sql(sql)

    def test_atomic_rollback(self):
        self.s.start('job')
        self.s.finish('job','new')
        self.s.sql("CREATE TRIGGER fail BEFORE INSERT ON receipts BEGIN SELECT RAISE(ABORT,'fault'); END")
        with self.assertRaises(lab.sqlite3.IntegrityError):
            self.s.adopt('key','job','new')
        self.assertEqual(self.s.head()[0],1)
        self.assertEqual(self.s.sql("SELECT status FROM candidates WHERE op='job'").fetchone()[0],'pending')

    def test_undo(self):
        before = self.s.head()[1]
        self.s.start('job')
        self.s.finish('job','new')
        self.s.adopt('key','job','new')
        with self.assertRaises(lab.Conflict):
            self.s.adopt('other-key','job','new')
        self.s.undo('key')
        self.assertEqual(self.s.head(),(3,before))

    def test_fingerprint(self):
        self.s.start('job')
        self.s.finish('job','new')
        self.s.sql("UPDATE runs SET fp='wrong'")
        with self.assertRaises(lab.Conflict):
            self.s.adopt('key','job','new')

