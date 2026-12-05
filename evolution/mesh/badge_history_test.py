
import json, hashlib
from pathlib import Path

def test_history_append_and_cap():
    from badge_history import RollingHistory
    h = RollingHistory(cap=5)
    for i in range(8):
        h.append({"gate": "sim", "status": "passing" if i % 2 == 0 else "failing", "timestamp": f"2026-12-04T00:0{i}:00Z"})
    assert len(h.entries) == 5
    assert h.entries[0]["timestamp"].endswith("03:00Z")
    assert h.entries[-1]["timestamp"].endswith("07:00Z")

def test_sparkline_deterministic():
    from badge_history import sparkline
    entries = [{"status": "passing"}, {"status": "failing"}, {"status": "passing"}]
    s1 = sparkline(entries)
    s2 = sparkline(entries)
    assert s1 == s2
    assert "passing" in s1 and "failing" in s1

def test_empty_history_safe():
    from badge_history import sparkline
    assert sparkline([]) == "no history"

def test_hash_stability():
    from badge_history import entry_hash
    e = {"gate": "sim", "status": "passing", "timestamp": "2026-12-04T00:00:00Z"}
    assert entry_hash(e) == entry_hash(e)

def test_tamper_detection():
    from badge_history import entry_hash
    e = {"gate": "sim", "status": "passing", "timestamp": "2026-12-04T00:00:00Z"}
    h = entry_hash(e)
    e["status"] = "failing"
    assert entry_hash(e) != h
