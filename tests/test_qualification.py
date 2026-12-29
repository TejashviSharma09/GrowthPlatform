import unittest
from phase0.qualification import Qualification

class QualificationTests(unittest.TestCase):
    def test_priority_and_permission_are_separate(self):
        q = Qualification((2, 2, 2, 1, 2))
        self.assertEqual(q.total, 9)
        self.assertTrue(q.priority)
        self.assertFalse(q.live_gate)
        self.assertTrue(Qualification(q.scores, True, True).live_gate)

    def test_unknown_or_blocked(self):
        self.assertIsNone(Qualification((2, 2, None, 2, 2)).total)
        self.assertFalse(Qualification((2, 2, 0, 2, 2), True, True).live_gate)
        self.assertFalse(Qualification((2, 2, 2, 0, 2), True, True).live_gate)

    def test_bad_values(self):
        for scores in [(1,), (2, 2, 3, 1, 2), (2, 2, True, 1, 2)]:
            with self.assertRaises(ValueError):
                Qualification(scores)
