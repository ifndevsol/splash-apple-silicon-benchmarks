"""Independent checks of the focused and full tail-latency series."""
import csv
import gzip
from pathlib import Path
import unittest

import tail_stats


class TailTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(Path(__file__).with_name('data') / 'tails.csv.gz', 'rt') as stream:
            cls.rows = list(csv.DictReader(stream))

    def test_control_and_paired_cases(self):
        result = tail_stats.load(self.rows)
        self.assertEqual(len(result), 4)
        self.assertEqual(len(self.rows), 24000)
        self.assertEqual(tail_stats.quantile(range(1, 3001), .99), 2970)

    def test_bad_rows(self):
        for key, bad in [('pos', '2'), ('dispatches', '0'), ('arm', 'unexpected'),
                         ('thermal', '4'), ('buffer_bytes', '-1'), ('gpu_us', 'inf'),
                         ('submit_us', 'nan'), ('wall_us', '0')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                tail_stats.load([dict(self.rows[0], **{key: bad}), *self.rows[1:]])
        for bad in (self.rows[:-1], [self.rows[1], *self.rows[1:]]):
            with self.assertRaises(ValueError):
                tail_stats.load(bad)

    def test_full_series_requires_all_shapes(self):
        with self.assertRaises(ValueError):
            tail_stats.load(self.rows, full=True)

    def test_tables_match_reports(self):
        root = Path(__file__).resolve().parent
        for doc in ('STEERING.md', 'STEERING.ru.md'):
            text = (root / doc).read_text(encoding='utf-8')
            for row in tail_stats.summarize(tail_stats.load(self.rows)):
                case = 'A/A' if row['n'] == 1 else row['mix']
                values = [' → '.join(f"{row[f'{m}_{arm}_{q}_us']:.4f}" for arm in ('seq', 'batch'))
                          for m, q in [('gpu', 'p50'), ('gpu', 'p95'), ('gpu', 'p99'), ('wall', 'p99')]]
                wins = [f"{row[m + '_p99_wins']}/6" for m in ('gpu', 'wall')]
                self.assertIn('| ' + ' | '.join([case, *values, *wins]) + ' |', text)

    def test_long_series_independent_reference(self):
        # Read adjacent pairs directly; no use of tail_stats or its slot numbering.
        from statistics import median

        root = Path(__file__).with_name('data')
        with (root / 'long-summary.csv').open() as stream:
            table = list(csv.DictReader(stream))
        self.assertEqual(len(table), 130)
        seen = set()
        groups = {}
        with gzip.open(root / 'long.csv.gz', 'rt') as raw:
            stream = csv.DictReader(raw)
            for first in stream:
                second = next(stream)
                key = tuple(first[k] for k in ('dtype', 'rows', 'mix', 'n'))
                point = int(first['block']), int(first['pair'])
                if (first['pos'] != '0' or second['pos'] != '1' or
                        any(first[k] != second[k] for k in
                            ('dtype', 'rows', 'mix', 'n', 'block', 'pair', 'buffer_bytes')) or
                        {first['arm'], second['arm']} != {'seq', 'batch'} or
                        first['thermal'] != '0' or second['thermal'] != '0'):
                    self.fail(f'invalid pair {key} {point}')
                if first['arm'] == 'batch':
                    first, second = second, first
                a, b = groups.setdefault(key, ([], []))
                if point != divmod(len(a), 500):
                    self.fail(f'out-of-order pair {key} {point}')
                a.append((float(first['gpu_us']), float(first['wall_us'])))
                b.append((float(second['gpu_us']), float(second['wall_us'])))
        for row in table:
            key = tuple(row[k] for k in ('dtype', 'rows', 'mix', 'n'))
            self.assertNotIn(key, seen)
            seen.add(key)
            for idx, metric in enumerate(('gpu', 'wall')):
                seq, batch = ([x[idx] for x in series] for series in groups[key])
                self.assertEqual(len(seq), 3000)
                for name, values in [('seq', seq), ('batch', batch)]:
                    ordered = sorted(values)
                    for q, expected in [(50, median(ordered)), (95, ordered[-151]),
                                        (99, ordered[-31])]:
                        self.assertLessEqual(abs(float(row[f'{metric}_{name}_p{q}_us'])
                                                 - expected / 36), 0.000000501)
                paired = median(100 * (y - x) / x for x, y in zip(seq, batch))
                self.assertLessEqual(abs(paired - float(row[metric + '_delta_pct'])), 0.000501)
                wins = sum(sorted(batch[i:i+500])[-6] < sorted(seq[i:i+500])[-6]
                           for i in range(0, 3000, 500))
                self.assertEqual(int(row[metric + '_p99_wins']), wins)
        self.assertEqual(seen, set(groups))

    def test_long_table_matches_reports(self):
        from statistics import median

        root = Path(__file__).resolve().parent
        with (root / 'data' / 'long-summary.csv').open() as stream:
            cases = [row for row in csv.DictReader(stream) if int(row['n']) > 1]
        for name in ('STEERING.md', 'STEERING.ru.md'):
            text = (root / name).read_text(encoding='utf-8')
            for n in (2, 3, 4, 8):
                group = [r for r in cases if int(r['n']) == n]
                self.assertEqual(len(group), 30)
                fields = [str(n), str(len(group))]
                for metric in ('gpu', 'wall'):
                    changes = [float(r[metric + '_delta_pct']) for r in group]
                    fields.extend([f'{median(changes):.1f}%',
                                   f'{min(changes):.1f}% … {max(changes):.1f}%'])
                self.assertIn('| ' + ' | '.join(fields) + ' |', text)
            for metric in ('gpu', 'wall'):
                for q in ('p50', 'p95', 'p99'):
                    self.assertTrue(all(float(r[f'{metric}_batch_{q}_us']) <
                                        float(r[f'{metric}_seq_{q}_us']) for r in cases))
                count = sum(int(r[metric + '_p99_wins']) for r in cases)
                self.assertIn(f'{count}/{6 * len(cases)}', text)

    def test_archive_p99(self):
        result = list(tail_stats.summarize(tail_stats.load(self.rows)))
        self.assertEqual(len(result), 4)
        mixed = next(x for x in result if x['mix'] == 'mixed')
        s, f = [[float(r['gpu_us']) for r in self.rows
                 if r['mix'] == 'mixed' and r['arm'] == arm] for arm in ('seq', 'batch')]
        for arm, series in zip(('seq', 'batch'), (s, f)):
            self.assertAlmostEqual(mixed[f'gpu_{arm}_p99_us'], sorted(series)[-31] / 36, places=6)


if __name__ == '__main__':
    unittest.main()
