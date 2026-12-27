"""Offline regression tests for the published tables."""
import hashlib
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Release(unittest.TestCase):
    def test_tables(self):
        output = subprocess.check_output([sys.executable, '-B', ROOT / 'analyze.py'])
        for name in ('README.md', 'README.ru.md'):
            self.assertIn(output.decode().strip(), (ROOT / name).read_text(encoding='utf8'))

    def test_evidence(self):
        for line in (ROOT / 'SHA256SUMS').read_text().splitlines():
            digest, name = line.split('  ')
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)


if __name__ == '__main__':
    unittest.main()
