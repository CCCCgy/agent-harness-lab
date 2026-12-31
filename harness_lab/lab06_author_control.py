import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .common import check, digest, pair, scratch

SCHEMA = """
CREATE TABLE revisions(id INTEGER PRIMARY KEY, parent INTEGER REFERENCES revisions, body TEXT);
CREATE TRIGGER immutable BEFORE UPDATE ON revisions BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER permanent BEFORE DELETE ON revisions BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TABLE runs(op TEXT PRIMARY KEY, base INTEGER REFERENCES revisions,
 a INTEGER,b INTEGER,fp TEXT,status TEXT);
CREATE TABLE meter(op TEXT PRIMARY KEY REFERENCES runs, held INTEGER);
CREATE TABLE candidates(op TEXT PRIMARY KEY, text TEXT, status TEXT);
CREATE TABLE receipts(op TEXT PRIMARY KEY, request TEXT, rev INTEGER);
INSERT INTO revisions VALUES(1,NULL,'她走进屋里。
桌上有封信。');
INSERT INTO candidates VALUES('old','弟弟带走钥匙','rejected'),('other','未采用的建议','pending');
"""


class Conflict(Exception):
    code = 409


class Store:
    def __init__(self,path,safe=True):
        self.safe = safe
        self.db = sqlite3.connect(path,isolation_level=None)
        self.sql = self.db.execute
        check(self.sql('PRAGMA journal_mode=WAL').fetchone()==('wal',),'WAL')
        self.sql('PRAGMA foreign_keys=ON')
        if not self.sql("SELECT 1 FROM sqlite_master WHERE name='runs'").fetchone():
            self.db.executescript(SCHEMA)

    @contextmanager
    def tx(self):
        with self.db:
            self.sql('BEGIN IMMEDIATE')
            yield

    def head(self):
        return self.sql('SELECT id,body FROM revisions ORDER BY id DESC LIMIT 1').fetchone()

    def append(self,text):
        return self.sql('INSERT INTO revisions(parent,body) VALUES(?,?)',
                        (self.head()[0],text)).lastrowid

    def edit(self,text):
        with self.tx():
            return self.append(text)

    def start(self,op):
        with self.tx():
            rev,body = self.head()
            a,b = 0,len(body.partition('\n')[0])
            self.sql("INSERT INTO runs VALUES(?,?,?,?,?,'running')",
                     (op,rev,a,b,digest(body[a:b])))
            self.sql('INSERT INTO meter VALUES(?,?)',(op,10))
            return '第七章：钥匙留给姐姐\n'+body

    def cancel(self,op):
        with self.tx():
            self.sql("UPDATE runs SET status='cancelled' WHERE op=? AND status='running'",(op,))
            if not self.safe:
                self.sql('UPDATE meter SET held=0 WHERE op=?',(op,))

    def finish(self,op,text):
        with self.tx():
            base,status = self.sql('SELECT base,status FROM runs WHERE op=?',(op,)).fetchone()
            if self.safe and (status!='running' or base!=self.head()[0]):
                return False
            self.sql("INSERT INTO candidates VALUES(?,?,'pending')",(op,text))
            self.sql("UPDATE runs SET status='ready' WHERE op=?",(op,))
            return True

    def adopt(self,key,op,text):
        request = digest(repr((op,text)))
        with self.tx():
            receipt = self.sql('SELECT request,rev FROM receipts WHERE op=?',(key,)).fetchone()
            if self.safe and receipt:
                if receipt[0]!=request:
                    raise Conflict()
                return receipt[1],True
            row = self.sql("""SELECT base,a,b,fp,c.text,c.status FROM runs r
                            JOIN candidates c USING(op) WHERE op=?""",(op,)).fetchone()
            if not row:
                raise Conflict()
            base,a,b,fp,suggestion,status = row
            rev,body = self.head()
            if self.safe and (base!=rev or digest(body[a:b])!=fp or
                              status!='pending' or text!=suggestion):
                raise Conflict()
            new = self.append(body[:a]+text+body[b:])
            self.sql("UPDATE candidates SET status='used' WHERE op=?",(op,))
            self.sql('INSERT OR REPLACE INTO receipts VALUES(?,?,?)',(key,request,new))
            return new,False

    def undo(self,key):
        with self.tx():
            rev,body = self.sql("""SELECT r.rev,p.body FROM receipts r
                JOIN revisions v ON v.id=r.rev JOIN revisions p ON p.id=v.parent
                WHERE r.op=?""",(key,)).fetchone()
            if self.safe and self.head()[0]!=rev:
                raise Conflict()
            self.append(body)

    def recover(self):
        with self.tx():
            if not self.safe:
                self.sql("UPDATE meter SET held=0 WHERE op IN (SELECT op FROM runs WHERE status='running')")
            self.sql("UPDATE runs SET status='unknown' WHERE status='running'")


def blocked(fn,*args):
    try:
        fn(*args)
    except Conflict as e:
        return e.code
    return 0


def simulate(safe, edit=True):
    with scratch() as folder:
        path = Path(folder)/'story.db'
        s = Store(path,safe)
        try:
            context = s.start('stale')
            check('钥匙留给姐姐' in context and '弟弟' not in context and '未采用' not in context,context)
            s.finish('stale','旧内容。')
            s.start('slow')
            reserved = s.sql("SELECT held FROM meter WHERE op='slow'").fetchone()[0]
            s.cancel('slow')
            manual = '姐姐推开门。\n桌上有封信。'
            if edit:
                check(s.edit(manual)==2,'revision')
            else:
                manual = s.head()[1]
            dirty = s.finish('slow','过时的结果。')
            check(s.head()[1]==manual,'overwrite')
            stale = blocked(s.adopt,'old-key','stale','旧内容。') if edit else None
            s.start('fresh')
            text = '姐姐推门。'
            s.finish('fresh',text)
            before = s.head()[0]
            first = s.adopt('click','fresh',text)
            second = s.adopt('click','fresh',text)
            resend = s.adopt('click','fresh',text)
            extra = s.head()[0]-before-1
            changed = blocked(s.adopt,'click','fresh','不同文本。')
            if safe:
                check(second==resend==(first[0],True) and s.head()[1]==text+'\n桌上有封信。',resend)
            edited = '姐姐收起信。\n夜深了。'
            s.edit(edited)
            undo = blocked(s.undo,'click')
            lost = s.head()[1]!=edited
            s.start('zombie')
            s.db.close()
            s = Store(path,safe)
            s.recover()
            held = dict(s.sql('SELECT op,held FROM meter'))
            check(s.sql("SELECT status FROM runs WHERE op='zombie'").fetchone()==('unknown',)
                  and len(held)==4,held)
            metrics = {'脏候选':int(dirty),'越权改稿':int(stale==0),'重复版本':extra,
                       '撤销误伤':int(lost),'取消预扣':held['slow'],'未知预扣':held['zombie'],
                       '改参响应':changed,'过期响应':stale,'重发复用':resend[1]}
            if edit:
                check(list(metrics.values())==([0,0,0,0,10,10,409,409,True] if safe else
                                           [1,1,2,1,0,0,0,0,False]),metrics)
            return dict(metrics=metrics,reserved=reserved,trace=['取材 · 已确认章节与草稿','Stop → rev_2' if edit else 'Stop → rev_1',
                        '迟到 · '+('写入候选' if dirty else '丢弃'),
                        f'采用版本 · {first[0]} → {second[0]} → {resend[0]}',
                        '撤销 · '+('409' if undo else '整章回滚'),f"冷恢复 · held {held['zombie']}"])
        finally:
            s.db.close()


def run():
    return pair(simulate)

