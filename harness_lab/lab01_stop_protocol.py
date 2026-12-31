from enum import Enum, auto
from .common import check, pair


class TurnPhase(Enum):
    AwaitingPermission = auto()
    Ready = auto()
    ExecutingTools = auto()
    Closing = auto()
    Closed = auto()


P = TurnPhase


class Turn:
    phase = P.AwaitingPermission

    def move(self, phase):
        if (self.phase, phase) not in zip(list(P), list(P)[1:]):
            raise ValueError((self.phase, phase))
        self.phase = phase


class ProtocolError(Exception):
    pass


def validate(events):
    pending = set()
    for kind, key in events:
        if kind == 'use':
            if key in pending:
                raise ProtocolError('duplicate use')
            pending.add(key)
        elif kind == 'notice':
            if pending:
                raise ProtocolError('400: missing tool_result')
        elif kind in ('ok', 'ToolCancelled') and key in pending:
            pending.remove(key)
        else:
            raise ProtocolError('unexpected result')
    if pending:
        raise ProtocolError('400: missing tool_result')


class Writer:
    def __init__(self):
        self.ledger = {}
        self.effects = []

    def write_file(self, operation_id, content):
        if operation_id in self.ledger:
            if self.ledger[operation_id] != content:
                raise ValueError('operation conflict')
            return self.ledger[operation_id]
        self.effects.append(content)
        if operation_id:
            self.ledger[operation_id] = content
        return content


def simulate(safe, interrupt=True):
    turn, writer = Turn(), Writer()
    calls = ['read', 'write_file', 'search']
    events = [('use', c) for c in calls]
    turn.move(P.Ready)
    turn.move(P.ExecutingTools)
    events.append(('ok', calls[0]))
    key = 'write:7' if safe else None
    writer.write_file(key, 'draft')  # side effect committed, receipt pending
    turn.move(P.Closing)
    if not interrupt:
        events.extend(('ok', c) for c in calls[1:])
    elif safe:
        events.extend(('ToolCancelled', c) for c in calls[1:])
    events.append(('notice', 'Stop' if interrupt else 'Done'))
    turn.move(P.Closed)
    before = len(writer.effects)
    if interrupt:
        writer.write_file(key, 'draft')  # explicit client resend
    status = 'OK'
    try:
        validate(events)
    except ProtocolError as e:
        status = str(e)
    return dict(metrics={'协议': status, '悬空调用': len(calls)-sum(k in ('ok', 'ToolCancelled') for k, _ in events),
                         '写入次数': len(writer.effects), '重发前写入': before},
                trace=[f'{k} · {v}' for k, v in events] + (['client resend'] if interrupt else []))


def run():
    rows = pair(simulate)
    for name, row in rows.items():
        safe = name == 'Hardened'
        check(list(row['metrics'].values()) == (['OK', 0, 1, 1] if safe else
              ['400: missing tool_result', 2, 2, 1]), row)
    return rows

