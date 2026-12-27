"""Analyze six 500-pair blocks separately from the original 20-pair runs."""
import argparse
import csv
import gzip
import math
from pathlib import Path
from statistics import median
import sys

from steering_stats import change, nearest as quantile


BLOCKS = 6
PAIRS = 500


def load(records, full=False):
    groups = {}
    for r in records:
        dtype, mix = r['dtype'], r['mix']
        rows, n, block, pair, pos, size, thermal = (int(r[k]) for k in (
            'rows', 'n', 'block', 'pair', 'pos', 'buffer_bytes', 'thermal'))
        arm = (block + pair + pos) % 2
        if not (dtype in ('bf16', 'fp32') and rows in (1, 16, 64, 65, 512)
                and n in (1, 2, 3, 4, 8) and mix in ('add', 'project', 'mixed')
                and (n > 1 or mix == 'add') and pos in (0, 1)
                and (full or (dtype == 'bf16' and rows == 16 and n <= 2))
                and r['arm'] == ('seq', 'batch')[arm] and thermal in range(4)
                and block in range(BLOCKS) and pair in range(PAIRS) and size > 0
                and int(r['stacks']) == 36 and int(r['dispatches']) == 36 * (1 if arm else n)):
            raise ValueError('invalid case, order or dispatch count')
        key = (dtype, rows, mix, n)
        if key not in groups:
            groups[key] = (size, [None] * (2 * PAIRS * BLOCKS))
        previous_size, slots = groups[key]
        slot = 2 * (block * PAIRS + pair) + arm
        if previous_size != size or slots[slot] is not None:
            raise ValueError('unmatched allocation or duplicate command')
        gpu, wall, build, submit = (float(r[k + '_us']) / 36
                                    for k in ('gpu', 'wall', 'build', 'submit'))
        if not all(math.isfinite(x) and x > 0 for x in (gpu, wall, build, submit)):
            raise ValueError('invalid time')
        slots[slot] = gpu, wall, thermal
    if len(groups) != (130 if full else 4) or any(None in s for _, s in groups.values()):
        raise ValueError('incomplete run')
    return groups


def summarize(groups):
    for (d, rows, mix, n), (size, slots) in sorted(groups.items()):
        row = dict(dtype=d, rows=rows, mix=mix, n=n, pairs=BLOCKS * PAIRS,
                   buffer_bytes=size, max_thermal=max(v[2] for v in slots))
        for m, metric in enumerate(('gpu', 'wall')):
            a, b = ([v[m] for v in slots[arm::2]] for arm in (0, 1))
            for arm, series in (('seq', a), ('batch', b)):
                for name, value in (('p50', median(series)), ('p95', quantile(series, .95)),
                                    ('p99', quantile(series, .99))):
                    row[f'{metric}_{arm}_{name}_us'] = round(value, 6)
            row[metric + '_delta_pct'] = round(median(change(x, y) for x, y in zip(a, b)), 3)
            row[metric + '_p99_wins'] = sum(
                quantile(b[i:i+PAIRS], .99) < quantile(a[i:i+PAIRS], .99)
                for i in range(0, len(a), PAIRS))
        yield row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--full', action='store_true', help='require all 130 cases, not four')
    args = parser.parse_args()
    with gzip.open(args.path, 'rt') as stream:
        results = list(summarize(load(csv.DictReader(stream), full=args.full)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(results[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(results)
