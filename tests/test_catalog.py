import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class CatalogCommandTests(unittest.TestCase):
    def execute(self, data):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        source = root / 'input.csv'
        source.write_text(data, encoding='utf-8')
        output = root / 'result'
        result = subprocess.run([sys.executable, ROOT / 'clean_catalog.py', source, '--out', output],
                                capture_output=True, text=True)
        return source, output, result
    def rows(self, path):
        with path.open(newline='') as stream:
            return list(csv.DictReader(stream))
    def test_synthetic_sample(self):
        source, out, run = self.execute((ROOT / 'input/catalog.csv').read_text())
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(source.read_text(), (ROOT / 'input/catalog.csv').read_text())
        summary = json.loads((out / 'summary.json').read_text())
        self.assertEqual((summary['input_records'], summary['accepted_records'], summary['rejected_records']), (24,16,8))
        self.assertEqual(summary['normalized_accepted'], 5)
        accepted = self.rows(out / 'accepted.csv')
        self.assertEqual(len({row['sku'] for row in accepted}), 16)
        mug = next(row for row in accepted if row['sku'] == 'P-101')
        self.assertEqual(mug, {'sku':'P-101','name':'Ceramic mug','price':'9.00','stock':'3','status':'active'})
        self.assertFalse(any(row['sku']=='P-200' for row in accepted))
        reasons = [row['reason'] for row in self.rows(out / 'rejected.csv')]
        self.assertEqual(reasons.count('duplicate_conflict'), 2)
        self.assertEqual(reasons.count('duplicate_exact'), 1)
    def test_invalid_duplicate_cannot_be_silently_accepted(self):
        _, out, run = self.execute('sku,name,price,stock,status\nXY,Good,1,3,active\nxy,Good,nan,3,active\n')
        self.assertEqual(run.returncode, 0)
        self.assertEqual(self.rows(out / 'accepted.csv'), [])
        self.assertEqual([r['reason'] for r in self.rows(out / 'rejected.csv')],
                         ['duplicate_conflict', 'duplicate_conflict;invalid_price'])
    def test_invalid_formula_and_decimal(self):
        _, out, run = self.execute('sku,name,price,stock,status\nXY,=1+1,0.001,0,active\n')
        self.assertEqual(run.returncode, 0)
        [row] = self.rows(out / 'rejected.csv')
        self.assertEqual(row['name'], "'=1+1")
        self.assertEqual(row['reason'], 'invalid_name;invalid_price')
    def test_malformed_input_does_not_emit_outputs(self):
        for data in ('name,sku\na,b\n', 'sku,name,price,stock,status\nXY,Short\n'):
            _, out, run = self.execute(data)
            self.assertEqual(run.returncode, 2)
            self.assertFalse(out.exists())

if __name__ == '__main__':
    unittest.main()
