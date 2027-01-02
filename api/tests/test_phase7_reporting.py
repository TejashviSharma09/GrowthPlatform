from app.modules.operations.reporting import ratio


def test_exit_metrics():
    assert ratio(3, 10)["percent"] == 30
    assert ratio(1, 3 + 1)["percent"] == 25
    assert ratio(0, 10)["percent"] == 0
    assert ratio(0, 0)["status"] == "insufficient data"
