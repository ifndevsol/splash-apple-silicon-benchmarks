"""Check paired statistics and integrity against the full public experiment."""
import csv
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import native_stats as native
import steering_stats as stats


class Steering(unittest.TestCase):
    def test_complete(self):
        data = Path(__file__).with_name('data') / 'fusion.csv.gz'
        with gzip.open(data, 'rt') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 31200)
        result = list(stats.analyze(rows))
        self.assertEqual(len(result), 130)
        self.assertTrue(all(r['pairs'] == 120 for r in result))
        for bad in (rows[:-1], [rows[1], *rows[1:]], [dict(rows[0], gpu_us='nan'), *rows[1:]],
                    [dict(rows[0], dispatches='0'), *rows[1:]]):
            with self.assertRaises(ValueError):
                list(stats.analyze(bad))

    def test_exact_tie_is_not_a_win(self):
        data = Path(__file__).with_name('data') / 'original.csv.gz'
        with gzip.open(data, 'rt') as f:
            rows = list(stats.analyze(csv.DictReader(f)))
        case = next(r for r in rows if (r['dtype'], r['rows'], r['mix'], r['n'])
                    == ('fp32', 65, 'add', 1))
        self.assertEqual(case['submit_wins'], 2)

    def test_native_records(self):
        self.assertEqual(len(native.read_runs()), 104)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'native-steps.csv').write_bytes((native.DATA / 'native-steps.csv').read_bytes())
            with (native.DATA / 'native.csv').open() as f:
                rows = list(csv.DictReader(f))
            for i, key, value in [(3, 'slot', '-1'), (0, 'digest', ''), (0, 'prompt', '0'),
                                  (0, 'total_ms', 'nan'), (0, 'prefill_ms', 'inf'),
                                  (0, 'first_group_ms', '-1'), (0, 'peak_backend_bytes', '-1')]:
                with self.subTest(key=key), patch.object(native, 'DATA', root):
                    with (root / 'native.csv').open('w', newline='') as f:
                        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                        writer.writeheader()
                        writer.writerows(dict(r, **{key: value}) if j == i else r for j, r in enumerate(rows))
                    with self.assertRaises(ValueError):
                        native.read_runs()

    def test_native_reports_match(self):
        root = Path(__file__).resolve().parent
        report = subprocess.check_output([sys.executable, '-B', root / 'native_stats.py'], text=True)
        for name in ('STEERING.md', 'STEERING.ru.md'):
            self.assertIn(report.strip(), (root / name).read_text(encoding='utf-8'))

    def test_metric(self):
        self.assertEqual(stats.change(10, 5), -50)
        self.assertEqual(stats.nearest([100, 1, 5, 6], .95), 100)


if __name__ == '__main__':
    unittest.main()
