"""Print the shared Markdown tables from the released measurements. No live I/O."""
import csv
import gzip
from math import isclose
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parent / 'data'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def table(header, rows):
    print('| ' + ' | '.join(header.split()) + ' |')
    print('|' + '---|' * len(header.split()))
    for row in rows:
        print('| ' + ' | '.join(map(str, row)) + ' |')
    print()


def span(values):
    return f'{median(values):.2f} [{min(values):.2f}, {max(values):.2f}]'


def delta(b, a):
    return 100 * (b['rate'] / a['rate'] - 1)


def requests():
    with (DATA / 'requests.csv').open() as f:
        rows = list(csv.DictReader(f))
    warm, live, switch = rows[:2], rows[2:34], rows[34:]
    require([x['stage'] for x in rows] == ['warm']*2 + ['measured']*32 + ['switch']*21, 'stages')
    require(len({x['hash'] for x in rows if x['task'] == 'count'}) == 1, 'count equality')
    for i, x in enumerate(rows):
        for k in ('rate', 'ms', 'ms_cycle', 'wall', 'frames', 'fps', 'frame_pct'):
            x[k] = float(x[k])
        x['cycles'] = int(x['cycles'])
        require(x['output'] == '384' and x['slots'] == '6676' and x['thermal'] == 'nominal'
                and x['pressure'] == 'warning' and x['restored'] == str(i == 0), 'controls')
        require(isclose(x['ms_cycle'], x['ms'] / x['cycles']) and x['rate'] > 0, 'timing')
        require((x['arm'] == 'B') == (x['frames'] > 0), 'renderer')
        x['prev'] = rows[i-1]['task'] if i else None
    order = 'text:ABBA count:BAAB text:BAAB count:ABBA count:ABBA text:BAAB count:BAAB text:ABBA'
    expected = [(s[:-5], c) for s in order.split() for c in s[-4:]]
    require([(r['task'], r['arm']) for r in live] == expected, 'render order')
    print(f"N = {len(rows)} · Σ tokens = {sum(int(x['output']) for x in rows)}")
    print()
    summary = []
    for task in ('count', 'text'):
        group = [r for r in live if r['task'] == task]
        for arm in 'AB':
            g = [r for r in group if r['arm'] == arm]
            summary.append([task, arm, len(g), span([r['rate'] for r in g]),
                            f"{median(r['ms_cycle'] for r in g):.2f}"])
        require(len({r['hash'] for r in group}) == (1 if task == 'count' else 16), 'digests')
    table('Task Arm n tok/s ms/cycle', summary)
    b = [r for r in live if r['arm'] == 'B']
    print('B: FPS', span([r['fps'] for r in b]), '· GPU interval %', span([r['frame_pct'] for r in b]))
    print()
    count = [r for r in live if r['task'] == 'count']
    pairs = [sorted(count[i:i+2], key=lambda x: x['arm']) for i in range(0, len(count), 2)]
    repeats = [(a, b) for a, b in pairs if a['prev'] == b['prev'] == 'count']
    table('Count pairs Δ(B/A)%', [[label, len(p), span([delta(b, a) for a, b in p])]
                                  for label, p in [('all', pairs), ('repeat', repeats)]])
    sequence = ['prime']
    for mode in 'TPPTPTTP':
        sequence.extend(['trigger', 'T1', 'T2'] if mode == 'T' else ['P1', 'P2'])
    require([r['condition'] for r in switch] == sequence, 'switch order')
    for r in switch:
        require(r['arm'] == 'A' and int(r['decode_loads']) == 40*r['cycles'], 'switch controls')
        require(r['task'] == ('text' if r['condition'] == 'trigger' else 'count'), 'task')
        r['mib'] = int(r['decode_read_bytes']) / 2**20 / r['cycles']
        r['work'] = float(r['decode_work']) / r['cycles']
    groups = {k: [r for r in switch if r['condition'] == k] for k in ('T1', 'T2', 'P1', 'P2')}
    keys = 'rate ms_cycle decode_read mib work prefill_wall wall'.split()
    summary = []
    for tag, g in groups.items():
        require(len(g) == 4 and all(int(r['decode_table']) == 0 for r in g), 'PLE')
        summary.append([tag] + [format(median(float(r[k]) for r in g), '.3f' if k == 'wall' else '.2f')
                                for k in keys])
    table('ID tok/s ms/cycle misses MiB/cycle host-ms/cycle prefill-ms client-s', summary)
    changes = [delta(t, p) for t, p in zip(groups['T1'], groups['P1'])]
    print('Δ(T1/P1)%:', ', '.join(f'{v:+.2f}' for v in changes), f'· median {median(changes):+.2f}')
    print()
    for tag in ('T1', 'P1'):
        g = groups[tag]
        misses = [int(r['decode_read']) for r in g]
        rates = [r['rate'] for r in g if r['cycles'] == 48]
        print(f'{tag}: misses {min(misses)}–{max(misses)} · 48 cycles (n={len(rates)}): {span(rates)} tok/s')
        print()


def traces():
    with gzip.open(DATA / 'cycles.csv.gz', 'rt') as f:
        reader = csv.reader(f)
        header = next(reader)
        runs = []
        for n in range(4):
            rows = []
            for i in range(1, 1025):
                row = list(map(float, next(reader)))
                require(len(row) == len(header) == 91 and row[:2] == [n, i], 'cycle layout')
                rows.append(row)
            runs.append(list(zip(*rows)))
        require(next(reader, None) is None, 'extra cycles')
    summary = []
    for n, run in enumerate(runs):
        require(run[2:4] == runs[0][2:4], 'rows and tokens')
        tokens, wall, host = sum(run[3]), sum(run[4]), sum(run[6])
        result = [n, f'{1000*tokens/wall:.2f}', f'{1000*tokens/(wall-host):.2f}']
        for section in (slice(None), slice(256, 384)):
            ratios = sorted(median(b[section]) / median(a[section])
                            for a, b in zip(runs[0][8:], run[8:]) if median(a[section]) > 50000)
            low, mid, high = [ratios[int((len(ratios)-1)*p)] for p in (.1, .5, .9)]
            result.extend([f'{sum(x > 1 for x in ratios)}/{len(ratios)}',
                           f'{mid:.3f} [{low:.3f}, {high:.3f}]'])
        summary.append(result)
    table('Run tok/s minus-host >1× ratio >1×(257–384) ratio(257–384)', summary)


def bandwidth():
    with (DATA / 'read.csv').open() as f:
        trials = list(csv.DictReader(f))
    require([int(r['trial']) for r in trials] == list(range(-4, 20)), 'read trials')
    for r in trials:
        require(isclose(float(r['GB_s']), 32 * 2**27 / float(r['gpu_ms']) / 1e6,
                        rel_tol=1e-7), 'rounded bandwidth')
    print('Read GB/s (n=20):', span([float(r['GB_s']) for r in trials[4:]]))


if __name__ == '__main__':
    requests()
    traces()
    bandwidth()
