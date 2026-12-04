"""Tests for RepairHistory."""
import os
import time
from repair_history import RepairHistory


def test_clean_history_stays_quiet(tmp_path):
    rh = RepairHistory(log_path=str(tmp_path / "rh.jsonl"))
    rh.record("sg-1", "quarantine", 2.0)
    assert rh.suspicion.get("sg-1", False) is False
    assert rh.partition_threshold("sg-1") == 2


def test_repeat_offender_gets_tightened_threshold(tmp_path):
    rh = RepairHistory(log_path=str(tmp_path / "rh.jsonl"))
    for i in range(3):
        rh.record("sg-bad", "quarantine", 3.0)
    assert rh.suspicion["sg-bad"] is True
    assert rh.partition_threshold("sg-bad") == 1


def test_log_survives_restart(tmp_path):
    path = str(tmp_path / "rh.jsonl")
    rh1 = RepairHistory(log_path=path)
    rh1.record("sg-2", "splice", 1.5)
    rh2 = RepairHistory(log_path=path)
    assert len(rh2.events) == 1
    assert rh2.events[0].subgroup == "sg-2"


def test_clean_subgroup_clears_suspicion(tmp_path):
    rh = RepairHistory(log_path=str(tmp_path / "rh.jsonl"))
    for _ in range(3):
        rh.record("sg-x", "quarantine", 2.5)
    assert rh.suspicion["sg-x"] is True
    # backdate events beyond the clean window
    for e in rh.events:
        e.timestamp = time.time() - (31 * 86400)
    rh.clear_suspicion("sg-x")
    assert rh.suspicion["sg-x"] is False
