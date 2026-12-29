"""Deterministic INR planning calculator, not a forecast."""
from decimal import Decimal, ROUND_CEILING
import argparse
import json

def nonnegative(value):
    try:
        value = Decimal(str(value))
    except Exception as e:
        raise ValueError("Expected a finite number") from e
    if not value.is_finite() or value < 0:
        raise ValueError("Expected a finite nonnegative amount")
    return value

def calculate(*, fee, monthly_cost, setup_fee, setup_cost, acquisition_cost,
              buyer_margin, buyer_usage, clients=1):
    fee, cost, setup, setup_c, cac, margin, usage = map(nonnegative,
        (fee, monthly_cost, setup_fee, setup_cost, acquisition_cost, buyer_margin, buyer_usage))
    if type(clients) is not int or clients < 0:
        raise ValueError("clients must be a nonnegative integer")
    contribution = fee - cost
    def break_even(amount):
        return (amount / margin).to_integral_value(rounding=ROUND_CEILING) if margin else None
    return {
        "mrr": fee * clients, "monthly_contribution": contribution * clients,
        "contribution_per_client": contribution,
        "contribution_margin_pct": contribution / fee * 100 if fee else None,
        "setup_contribution": setup - setup_c,
        "cac_payback_months_excluding_setup": cac / contribution if contribution > 0 else None,
        "buyer_recurring_break_even_outcomes": break_even(fee + usage),
        "buyer_first_month_break_even_outcomes": break_even(fee + usage + setup),
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    defaults = {"fee":"3000","monthly-cost":"1350","setup-fee":"5000",
                "setup-cost":"4000","acquisition-cost":"3000",
                "buyer-margin":"600","buyer-usage":"600"}
    for key,value in defaults.items():
        parser.add_argument("--"+key, default=value)
    parser.add_argument("--clients", type=int, default=1)
    args = parser.parse_args()
    try:
        result = calculate(**vars(args))
    except ValueError as e:
        parser.error(str(e))
    print(json.dumps(result, default=str, indent=2))
