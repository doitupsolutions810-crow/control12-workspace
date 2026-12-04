"""Tests for heartbeat_monitor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from heartbeat_monitor import (
    GapReading,
    HeartbeatMarkdownRenderer,
    HeartbeatMonitor,
    HeartbeatMonitorVerifier,
    HeartbeatReading,
    SealTimestamp,
)


UTC = timezone.utc


def _ts(tag: str, days: float, prior: str = "") -> SealTimestamp:
    return SealTimestamp(
        tag=tag,
        sealed_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=days),
        prior_tag=prior,
    )


def test_normal_cadence_no_flag():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
        _ts("s4", 3, "s3"),
    ]
    reading = HeartbeatMonitor(entries).assess()
    assert reading.is_healthy
    assert reading.silence_flags == []
    assert reading.chain_length == 4


def test_doubled_gap_fires_with_duration():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
        _ts("s4", 6, "s3"),  # 4-day gap vs 1-day median
    ]
    reading = HeartbeatMonitor(entries).assess()
    assert not reading.is_healthy
    assert len(reading.silence_flags) == 1
    flag = reading.silence_flags[0]
    assert flag.newer_tag == "s4"
    assert flag.gap_seconds == 4 * 86400
    assert flag.median_seconds == 86400
    assert flag.threshold_seconds == 2 * 86400


def test_fewer_than_three_seals_refuses():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
    ]
    reading = HeartbeatMonitor(entries).assess()
    assert reading.gaps == []
    assert reading.rolling_median_seconds == 0.0
    assert reading.silence_flags == []
    assert reading.chain_length == 2


def test_seal_deterministic_across_rebuilds():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
        _ts("s4", 3, "s3"),
    ]
    r1 = HeartbeatMonitor(entries).assess()
    r2 = HeartbeatMonitor(entries).assess()
    assert HeartbeatMonitorVerifier.seal(r1) == HeartbeatMonitorVerifier.seal(r2)
    assert HeartbeatMonitorVerifier.verify(entries, HeartbeatMonitorVerifier.seal(r1))


def test_tampered_seal_rejected():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
    ]
    reading = HeartbeatMonitor(entries).assess()
    assert not HeartbeatMonitorVerifier.verify(entries, "0" * 64)


def test_markdown_zero_javascript():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
        _ts("s4", 6, "s3"),
    ]
    reading = HeartbeatMonitor(entries).assess()
    md = HeartbeatMarkdownRenderer.render(reading)
    assert "<script" not in md.lower()
    assert "SILENCE DETECTED" in md
    assert "s4" in md


def test_empty_timeline_safety():
    reading = HeartbeatMonitor([]).assess()
    assert reading.chain_length == 0
    assert reading.is_healthy
    md = HeartbeatMarkdownRenderer.render(reading)
    assert "too short" in md
