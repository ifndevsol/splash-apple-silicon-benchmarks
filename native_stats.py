"""Summarize complete B1 runs without treating individual cycles as independent runs."""
from collections import defaultdict
import csv
import math
import re
from pathlib import Path
from statistics import median

DATA = Path(__file__).with_name('data')
ORDER = ('ZAFS', 'ASZF', 'SFAZ', 'FZSA')


def require(ok):
    if not ok:
        raise ValueError('incomplete or inconsistent native run')


def key(r):
    return r['workload'], int(r['block']), r['arm']


def read_runs():
    steps = defaultdict(list)
    with (DATA / 'native-steps.csv').open() as f:
        for r in csv.DictReader(f):
            seq = steps[key(r)]
            require(len(seq) == int(r['cycle']) and int(r['commands']) > 0)
            require(int(r['expert_bytes']) >= 0 and int(r['rows']) > 0 and int(r['tokens']) > 0)
            require(all(math.isfinite(float(r[k])) and float(r[k]) > 0 for k in ('wall_ms', 'gpu_ms', 'rows', 'tokens')))
            seq.append(r)
    runs = {}
    with (DATA / 'native.csv').open() as f:
        for r in csv.DictReader(f):
            k = key(r)
            m, b, arm = k
            require(k not in runs and k in steps and b in range(-1, 12))
            seq = steps.pop(k)
            slot = int(r['slot'])
            require(0 <= slot < 4 and arm == ORDER[max(0, b) % 4][slot])
            require(int(r['prompt']) == {'chat': 512, 'counting': 39}.get(m))
            require(int(r['stacks']) >= 0 and re.fullmatch('[a-f0-9]{16}', r['digest']))
            times = [float(r[name]) for name in ('prefill_ms', 'first_group_ms', 'total_ms')]
            require(all(math.isfinite(t) and t > 0 for t in times) and times == sorted(times))
            require(len(seq) == int(r['cycles']) and (arm in 'SF') == (int(r['stacks']) > 0))
            require(sum(int(s['tokens']) for s in seq) == int(r['tokens']) == 128)
            require(0 < int(r['peak_backend_bytes']) <= 18038862643)
            wall = sum(float(s['wall_ms']) for s in seq)
            runs[k] = dict(tps=128000 / wall, pp_tps=int(r['prompt']) * 1000 / float(r['prefill_ms']),
                           prefill=float(r['prefill_ms']), first=float(r['first_group_ms']),
                           total=float(r['total_ms']), tokens_cycle=128 / len(seq),
                           cycle_ms=wall / len(seq), digest=r['digest'],
                           work=[(s['rows'], s['tokens']) for s in seq],
                           reads=[s['expert_bytes'] for s in seq])
    require(not steps and set(runs) == {(m, b, a) for m in ('chat', 'counting') for b in range(-1, 12) for a in 'ZASF'})
    return runs


def report():
    runs = read_runs()
    for m in ('counting', 'chat'):
        print(m, '12 warm runs per arm; medians')
        names = 'tps pp_tps prefill first total tokens_cycle cycle_ms'.split()
        print('arm', *names)
        for a in 'ZASF':
            print(a, *(f'{median(runs[m, b, a][n] for b in range(12)):.3f}' for n in names))
        pairs = [(runs[m, b, 'S'], runs[m, b, 'F']) for b in range(12)]
        require(all(s['work'] == f['work'] and s['digest'] == f['digest'] for s, f in pairs))
        matched = [100 * (f['tps'] / s['tps'] - 1) for s, f in pairs if s['reads'] == f['reads']]
        print('same expert read-byte counts at every cycle:', len(matched))
        if matched:
            print(f'matched subset only: median tps change {median(matched):+.3f}%')
        for n in ('tps', 'total', 'prefill', 'first'):
            diff = [100 * (f[n] / s[n] - 1) for s, f in pairs]
            print(f'{n}: median change {median(diff):+.3f}% [{min(diff):+.3f}, {max(diff):+.3f}], positive {sum(x>0 for x in diff)}/12')


if __name__ == '__main__':
    report()
