"""Tests for witness_staleness_forecast.py."""

import hashlib
import json
from datetime import datetime, timedelta, timezone

from witness_staleness_forecast import (
    WitnessRecord, WitnessStalenessForecast, ScheduledRetest, STALENESS_WINDOW, FORECAST_HORIZON
)


def _fresh(module="core", days_ago=1, compliant=True, revoked=False):
    return WitnessRecord(
        module=module,
        sealed_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        compliant=compliant,
        revoked=revoked,
        payload_hash=hashlib.sha256(module.encode()).hexdigest(),
    )


def test_fresh_witness_not_at_risk():
    store = {"core": _fresh(days_ago=1)}
    forecast = WitnessStalenessForecast(store)
    assert forecast.at_risk_modules() == []
    assert forecast.would_block_graduation("core") is False


def test_aging_witness_flagged_within_horizon():
    store = {"core": _fresh(days_ago=5)}  # 5 days old, window is 7, horizon 3 -> at risk
    forecast = WitnessStalenessForecast(store)
    assert "core" in forecast.at_risk_modules()
    schedules = forecast.schedule_retests()
    assert len(schedules) == 1
    assert schedules[0].module == "core"
    assert schedules[0].scheduled_for <= datetime.now(timezone.utc) + FORECAST_HORIZON


def test_expired_witness_blocks_and_schedules_immediately():
    store = {"core": _fresh(days_ago=8)}  # past the 7-day window
    forecast = WitnessStalenessForecast(store)
    assert forecast.would_block_graduation("core") is True
    schedules = forecast.schedule_retests()
    assert len(schedules) == 1
    assert schedules[0].scheduled_for <= datetime.now(timezone.utc)  # overdue, fire now


def test_revoked_witness_ignored_by_forecast():
    store = {"core": _fresh(days_ago=2, revoked=True)}
    forecast = WitnessStalenessForecast(store)
    assert forecast.at_risk_modules() == []
    assert forecast.would_block_graduation("core") is True


def test_schedule_seal_deterministic():
    rec = ScheduledRetest(
        module="core",
        witness_sealed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        scheduled_for=datetime(2026, 1, 5, tzinfo=timezone.utc),
        reason="test reason",
    )
    assert rec.seal() == rec.seal()
    other = ScheduledRetest(
        module="core",
        witness_sealed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        scheduled_for=datetime(2026, 1, 6, tzinfo=timezone.utc),  # different date
        reason="test reason",
    )
    assert rec.seal() != other.seal()


def test_nonexistent_module_blocks():
    forecast = WitnessStalenessForecast({})
    assert forecast.would_block_graduation("ghost") is True
    assert forecast.at_risk_modules() == []


if __name__ == "__main__":
    test_fresh_witness_not_at_risk()
    test_aging_witness_flagged_within_horizon()
    test_expired_witness_blocks_and_schedules_immediately()
    test_revoked_witness_ignored_by_forecast()
    test_schedule_seal_deterministic()
    test_nonexistent_module_blocks()
    print("6 of 6 passing")
