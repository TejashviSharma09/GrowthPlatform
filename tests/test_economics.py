import unittest
from decimal import Decimal
from phase0.economics import calculate

BASE = dict(fee=3000, monthly_cost=1350, setup_fee=5000, setup_cost=4000,
            acquisition_cost=3000, buyer_margin=600, buyer_usage=600)

class EconomicsTests(unittest.TestCase):
    def test_reference(self):
        r = calculate(**BASE, clients=10)
        self.assertEqual(r["mrr"],30000)
        self.assertEqual(r["monthly_contribution"],16500)
        self.assertEqual(r["contribution_margin_pct"],55)
        self.assertEqual(r["buyer_recurring_break_even_outcomes"],6)
        self.assertEqual(r["buyer_first_month_break_even_outcomes"],15)

    def test_undefined_when_unprofitable_or_no_margin(self):
        r = calculate(**{**BASE,"fee":0,"buyer_margin":0})
        self.assertIsNone(r["contribution_margin_pct"])
        self.assertIsNone(r["cac_payback_months_excluding_setup"])
        self.assertIsNone(r["buyer_recurring_break_even_outcomes"])

    def test_negative_and_nonfinite_rejected(self):
        for value in [-1, "NaN", "Infinity"]:
            with self.assertRaises(ValueError):
                calculate(**{**BASE, "fee":value})
        with self.assertRaises(ValueError):
            calculate(**BASE, clients=-1)
