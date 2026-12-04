"""Tests for RouteMemory."""
import time
from route_memory import RouteMemory


def test_fast_clean_corridor_earns_priority():
    rm = RouteMemory()
    for _ in range(5):
        rm.record_delivery("a", "b", 40.0, "delivered")
    stats = rm.get_stats("a", "b")
    assert stats.success_rate() == 1.0
    assert stats.median_latency() == 40.0


def test_slow_reliable_ranks_by_latency():
    rm = RouteMemory()
    for _ in range(5):
        rm.record_delivery("a", "c", 80.0, "delivered")
    stats = rm.get_stats("a", "c")
    assert stats.median_latency() == 80.0


def test_dropped_corridor_avoided():
    rm = RouteMemory()
    rm.record_delivery("a", "d", 50.0, "dropped")
    rm.record_delivery("a", "d", 50.0, "dropped")
    stats = rm.get_stats("a", "d")
    assert stats.success_rate() == 0.0


def test_memory_decay_restores_route():
    rm = RouteMemory()
    rec = rm.corridors.setdefault(("a", "e"), __import__("route_memory").CorridorStats(corridor=("a", "e")))
    old = __import__("route_memory").DeliveryRecord(
        corridor=("a", "e"), latency_ms=30.0, outcome="dropped",
        timestamp=time.time() - (8 * 86400))  # 8 days ago, past half-life
    rec.records.append(old)
    for _ in range(3):
        rm.record_delivery("a", "e", 30.0, "delivered")
    stats = rm.get_stats("a", "e")
    assert stats.success_rate() > 0.5
