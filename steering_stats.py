"""Validate complete counterbalanced runs. Negative changes mean less time."""
from collections import defaultdict
import csv
from fractions import Fraction
import gzip
import math
from pathlib import Path
from statistics import median
import sys


def change(a, b):
    return 100 * (b / a - 1)


def nearest(xs, p):
    return sorted(xs)[math.ceil(p * len(xs)) - 1]


def analyze(records):
    groups = defaultdict(dict)
    for r in records:
        d, mix, arm = r['dtype'], r['mix'], r['arm']
        rows, n, block, pair, pos, count, allocated = (int(r[k]) for k in (
            'rows', 'n', 'block', 'pair', 'pos', 'dispatches', 'buffer_bytes'))
        if not (d in ('bf16', 'fp32') and rows in (1, 16, 64, 65, 512)
                and mix in ('add', 'project', 'mixed') and n in (1, 2, 3, 4, 8)
                and (n != 1 or mix == 'add') and pos in (0, 1)
                and block in range(6) and pair in range(20) and int(r['stacks']) == 36
                and arm == ('batch' if (block + pair + pos) % 2 else 'seq')
                and count == 36 * (n if arm == 'seq' else 1) and allocated > 0):
            raise ValueError('invalid case, order or dispatch count')
        group = groups[d, rows, mix, n]
        key = block, pair, arm
        if key in group:
            raise ValueError('duplicate command')
        # Keep recorded decimal times exact until comparing each block median
        # with zero. Opposite central changes can cancel to a true tie.
        v = {k: Fraction(r[k + '_us']) / 36 for k in ('gpu', 'build', 'submit', 'wall')}
        if not all(x > 0 for x in v.values()):
            raise ValueError('invalid time')
        v['host'] = v['build'] + v['submit']
        v['bytes'] = allocated
        v['thermal'] = int(r['thermal'])
        group[key] = v
    if len(groups) != 130:
        raise ValueError('missing shape')
    for (d, rows, mix, n), group in sorted(groups.items()):
        if len(group) != 240 or len({v['bytes'] for v in group.values()}) != 1:
            raise ValueError('incomplete or unmatched group')
        summary = dict(dtype=d, rows=rows, mix=mix, n=n, pairs=120,
                       buffer_bytes=next(iter(group.values()))['bytes'],
                       max_thermal=max(v['thermal'] for v in group.values()))
        for metric in ('gpu', 'host', 'wall', 'build', 'submit'):
            series = []
            for arm in ('seq', 'batch'):
                x = [group[b, i, arm][metric] for b in range(6) for i in range(20)]
                series.append(x)
                for name, value in [('p50', median(x)), ('p95', nearest(x, .95)),
                                    ('p99', nearest(x, .99))]:
                    summary[f'{metric}_{arm}_{name}_us'] = float(round(value, 6))
            delta = [change(a, b) for a, b in zip(*series)]
            blocks = [median(delta[i:i+20]) for i in range(0, 120, 20)]
            summary[metric + '_delta_pct'] = float(round(median(delta), 3))
            summary[metric + '_min_block_pct'] = float(round(min(blocks), 3))
            summary[metric + '_max_block_pct'] = float(round(max(blocks), 3))
            summary[metric + '_wins'] = sum(x < 0 for x in blocks)
        yield summary


if __name__ == '__main__':
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('data') / 'fusion.csv.gz'
    with gzip.open(path, 'rt') as f:
        output = list(analyze(csv.DictReader(f)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(output[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(output)
