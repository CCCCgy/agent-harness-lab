import hashlib
import os
import tempfile
from pathlib import Path

TEMP = Path(os.environ.get("HARNESS_LAB_TEMP", r"D:\NarrativeOS-runtime\temp\agent-harness-lab-tmp")).absolute()
ROOT = Path(__file__).resolve().parents[1]


def setup():
    for p in (ROOT, TEMP):
        if p.resolve(strict=True) != p:
            raise RuntimeError(p)
    for key in ('TEMP', 'TMP', 'TMPDIR'):
        os.environ[key] = str(TEMP)
    tempfile.tempdir = str(TEMP)


def scratch():
    setup()
    return tempfile.TemporaryDirectory(dir=TEMP)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check(condition, detail):
    if not condition:
        raise AssertionError(detail)


def pair(fn):
    return {name: fn(flag) for name, flag in [('Buggy', False), ('Hardened', True)]}


class Clock:
    def __init__(self):
        self.t = 0

    def tick(self):
        self.t += 1
        return self.t


class Gateway:
    def __init__(self):
        self.prefix = ()

    def send(self, tokens):
        hit = 0
        for a, b in zip(self.prefix, tokens):
            if a != b:
                break
            hit += 1
        self.prefix = tokens
        return len(tokens), hit

