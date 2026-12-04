"""Tests for provenanced_heartbeat_monitor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from heartbeat_monitor import SealTimestamp
from provenanced_heartbeat_monitor import (
    JoinDepthReading,
    JoinProvenance,
    JoinProvenancedHeartbeatMonitor,
    ProvenancedHeartbeatMarkdownRenderer,
    ProvenancedHeartbeatVerifier,
)


UTC = timezone.utc


def _ts(tag: str, days: float, prior: str = "") -> SealTimestamp:
    return SealTimestamp(
        tag=tag,
        sealed_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=days),
        prior_tag=prior,
    )


def _join(node: str, days: float, tip: str, decision: str = "boot_allowed") -> JoinProvenance:
    return JoinProvenance(
        node_id=node,
        joined_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=days),
        pinned_tip_hash=tip,
        decision=decision,
    )


def test_node_joining_mid_chain_has_truncated_memory():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 2, "s1"),
        _ts("s3", 4, "s2"),
        _ts("s4", 6, "s3"),
    ]
    joins = [
        _join("n1", 3, "abc"),  # joins after s2, before s3
    ]
    reading = JoinProvenancedHeartbeatMonitor(entries, joins).assess()
    assert len(reading.join_depths) == 1
    d = reading.join_depths[0]
    assert d.node_id == "n1"
    assert d.seals_reachable == 2  # s1, s2
    assert not d.full_ancestry
    assert d.oldest_seal_reached == "s1"
    assert d.memory_depth_seconds == 3 * 86400


def test_node_joining_at_genesis_has_full_ancestry():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
    ]
    joins = [
        _join("n1", 0, "abc"),
    ]
    reading = JoinProvenancedHeartbeatMonitor(entries, joins).assess()
    d = reading.join_depths[0]
    assert d.full_ancestry
    assert d.seals_reachable == 3


def test_shallowest_and_deepest_memory_reported():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 2, "s1"),
        _ts("s3", 4, "s2"),
        _ts("s4", 6, "s3"),
    ]
    joins = [
        _join("early", 1, "a"),
        _join("late", 5, "b"),
    ]
    reading = JoinProvenancedHeartbeatMonitor(entries, joins).assess()
    assert reading.shallowest_memory_seconds == 1 * 86400
    assert reading.deepest_memory_seconds == 5 * 86400
    assert reading.nodes_with_full_ancestry == 1


def test_seal_deterministic_and_verifiable():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
    ]
    joins = [
        _join("n1", 1.5, "abc"),
    ]
    r1 = JoinProvenancedHeartbeatMonitor(entries, joins).assess()
    r2 = JoinProvenancedHeartbeatMonitor(entries, joins).assess()
    assert ProvenancedHeartbeatVerifier.seal(r1) == ProvenancedHeartbeatVerifier.seal(r2)
    assert ProvenancedHeartbeatVerifier.verify(entries, joins, ProvenancedHeartbeatVerifier.seal(r1))


def test_tampered_seal_rejected():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
    ]
    joins = [
        _join("n1", 1.5, "abc"),
    ]
    assert not ProvenancedHeartbeatVerifier.verify(entries, joins, "0" * 64)


def test_markdown_includes_provenance_no_javascript():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 2, "s1"),
        _ts("s3", 4, "s2"),
    ]
    joins = [
        _join("n1", 3, "abc"),
    ]
    reading = JoinProvenancedHeartbeatMonitor(entries, joins).assess()
    md = ProvenancedHeartbeatMarkdownRenderer.render(reading)
    assert "<script" not in md.lower()
    assert "Join-Timestamp Provenance" in md
    assert "n1" in md
    assert "not" in md.lower() or "no" in md.lower()  # truncated ancestry visible


def test_empty_joins_safe():
    entries = [
        _ts("s1", 0, "mesh-genesis"),
        _ts("s2", 1, "s1"),
        _ts("s3", 2, "s2"),
    ]
    reading = JoinProvenancedHeartbeatMonitor(entries, []).assess()
    assert reading.join_depths == []
    assert reading.shallowest_memory_seconds == 0.0
    md = ProvenancedHeartbeatMarkdownRenderer.render(reading)
    assert "Full ancestry" in md
