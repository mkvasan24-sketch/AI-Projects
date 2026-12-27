from monitor.monitor import Monitor

BROKEN = {"requests": 50, "error_rate": 0.8}
HEALTHY = {"requests": 50, "error_rate": 0.0}
QUIET = {"requests": 2, "error_rate": 1.0}


def test_one_alert_per_outage(tmp_path):
    monitor = Monitor(tmp_path / "m.db")
    assert [monitor.check(BROKEN) for _ in range(5)] == ["opened", None, None, None, None]


def test_restarting_the_monitor_does_not_alert_again(tmp_path):
    Monitor(tmp_path / "m.db").check(BROKEN)
    assert Monitor(tmp_path / "m.db").check(BROKEN) is None


def test_closes_after_recovery_then_alerts_for_the_next_outage(tmp_path):
    monitor = Monitor(tmp_path / "m.db")
    monitor.check(BROKEN)
    assert [monitor.check(HEALTHY) for _ in range(3)] == [None, None, "closed"]
    assert monitor.check(BROKEN) == "opened"


def test_too_little_traffic_neither_opens_nor_closes(tmp_path):
    monitor = Monitor(tmp_path / "m.db")
    assert monitor.check(QUIET) is None
    monitor.check(BROKEN)
    assert [monitor.check(QUIET) for _ in range(5)] == [None] * 5
