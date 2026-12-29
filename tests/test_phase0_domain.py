import unittest
from phase0.domain import Lead, State, STAFF

class DomainTests(unittest.TestCase):
    def test_lifecycle(self):
        lead = Lead(1, "salon", ())
        assigned = lead.transition(State.ASSIGNED, STAFF[0])
        self.assertEqual(assigned.staff, STAFF[0])
        self.assertIsNotNone(assigned.callback)
        won = assigned.transition(State.CONTACTED).transition(State.WON)
        self.assertFalse(won.pending)
        self.assertTrue(lead.pending)
        with self.assertRaises(ValueError):
            won.transition(State.ASSIGNED, STAFF[1])

    def test_invalid_transition_and_assignment(self):
        lead = Lead(1, "gym", ())
        for target, staff in [(State.WON, None), (State.ASSIGNED, None),
                              (State.ASSIGNED, "unknown")]:
            with self.assertRaises(ValueError):
                lead.transition(target, staff)

    def test_lost_removes_pending(self):
        lead = Lead(1, "gym", ()).transition(State.ASSIGNED, STAFF[0])
        self.assertFalse(lead.transition(State.LOST).pending)
