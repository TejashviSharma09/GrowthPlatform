from app.modules.operations.commercial import forecast, reward_points, stock_delta


def test_reward_and_movement_math():
    assert reward_points(9999) == 0
    assert reward_points(25000) == 2
    assert (
        sum(
            stock_delta(k, n)
            for k, n in [
                ("opening", 100),
                ("receipt", 50),
                ("usage", 20),
                ("waste", 5),
                ("count", 125),
            ]
        )
        == 125
    )


def test_forecast_sparse_and_seasonal_baseline():
    assert forecast([0] * 56)["status"] == "insufficient data"
    result = forecast([1, 2, 3, 4, 5, 6, 7] * 8)
    assert result["recommended"] == "prior_week"
    assert result["baseline_mae"] == 0
    assert result["next_7_days"] == [1, 2, 3, 4, 5, 6, 7]
