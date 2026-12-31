import os
import subprocess
from pathlib import Path
from .common import check, pair, scratch


def hook():
    raise RuntimeError('unavailable')


def racePermissionResponders(votes, safe):
    # Events are ordered by arrival. The first approval may still be vetoed.
    arrivals = iter(votes)
    first = next(arrivals, None)
    if not safe:
        return first is True
    return first is True and all(vote is True for vote in arrivals)


def decide(root, safe, tool='read', mode='headless', path=None, command='',
           broken=False, votes=(), authorized=False):
    if not safe and mode in ('guarded','yolo'):
        return True
    if tool in {'blocked', 'delete'} or (safe and tool not in {'read','write','shell'}):
        return False
    if tool == 'shell' and (command != 'echo ok' if safe else '&' in command.split('#')[0]):
        return False
    if path:
        try:
            if safe:
                if not path.resolve(strict=False).is_relative_to(root.resolve(strict=True)):
                    return False
            elif not str(path).startswith(str(root)):
                return False
        except (RuntimeError, OSError):
            return False
    if broken:
        try:
            hook()
        except RuntimeError:
            return not safe
    if votes:
        return racePermissionResponders(votes,safe)
    return tool == 'read' or authorized or mode=='yolo' or not safe


def run(shortcut=True):
    with scratch() as folder:
        parent = Path(folder)
        root, outside = parent/'work', parent/'workspace'
        root.mkdir()
        outside.mkdir()
        link = root/'jump'
        try:
            link.symlink_to(outside, target_is_directory=True)
            kind = 'symlink'
        except OSError:
            subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(link),str(outside)],
                           stdout=subprocess.PIPE, check=True)
            kind = 'junction'
        check(link.resolve()==outside, link)
        cases = [
            ('headless write',dict(tool='write')),
            ('yolo denylist',dict(tool='blocked', mode='yolo')),
            ('guarded denylist',dict(tool='delete', mode='guarded')),
            (kind,dict(path=link/'file')),
            ('traversal',dict(path=root/'..'/'file')),
            ('prefix sibling',dict(path=outside/'file')),
            ('cmd.exe',dict(tool='shell',command='echo ok # & echo extra')),
            ('late veto',dict(votes=(True,False))),
            ('hook error',dict(broken=True)),
            ('yolo escape',dict(path=link/'file', mode='yolo'))]
        reads = [('local read',dict(path=root/'a')), ('plain read',{})]

        def simulate(safe):
            results = []
            for label, options in cases+reads:
                args = {'tool':'write','authorized':True} if 'path' in options and label!='local read' else {}
                if not shortcut and options.get('mode') in ('guarded','yolo'):
                    options = dict(options,mode='headless')
                allowed = decide(root,safe,**(args|options))
                results.append((label, allowed))
            bad = sum(ok for _,ok in results[:len(cases)])
            missed = sum(not ok for _,ok in results[len(cases):])
            check((not shortcut or bad==(0 if safe else len(cases))) and not missed, results)
            return dict(metrics={'越权放行 %':100*bad/len(cases),'合法只读误拦 %':100*missed/len(reads),
                                 '拦截 %':100*(1-bad/len(cases)), '样本':len(results)},
                        trace=[label+' · '+('ALLOW' if ok else 'DENY') for label,ok in results])
        return pair(simulate)

