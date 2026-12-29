import csv
from collections import Counter
from pathlib import Path
import unittest

class ProspectTemplateTests(unittest.TestCase):
    def test_slots_are_unique_and_empty(self):
        path = Path(__file__).resolve().parents[1] / 'docs/business/phase0/03-prospect-register.csv'
        with path.open(newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['slot_id'] for r in rows}), 50)
        self.assertEqual(Counter(r['planned_segment'] for r in rows),
                         {'salon': 20, 'gym': 20, 'alternative': 10})
        self.assertTrue(all(not v for r in rows for k,v in r.items()
                            if k not in {'slot_id','planned_segment'}))
