import os, sys, time
sys.path.insert(0, "evolution/mesh")
from repair_history import RepairHistory

LOG = "/tmp/repair_test_log.jsonl"

def setup():
    if os.path.exists(LOG):
        os.remove(LOG)
    return RepairHistory(path=LOG)

def test_clean_history_quiet():
    rh = setup()
    assert not rh.is_suspicious("sg-a")
    assert rh.lowered_threshold("sg-a") == 2

def test_repeat_offender_tightened():
    rh = setup()
    now = time.time()
    for _ in range(3):
        rh.log_repair("sg-b", 3, "partition")
    assert rh.is_suspicious("sg-b")
    assert rh.lowered_threshold("sg-b") == 1

def test_survives_restart():
    rh = setup()
    rh.log_repair("sg-c", 2, "lag")
    rh2 = RepairHistory(path=LOG)
    rh2.load()
    assert len(rh2.events) == 1
    assert rh2.events[0]["subgroup"] == "sg-c"

def test_clean_clears_suspicion():
    rh = setup()
    for _ in range(3):
        rh.log_repair("sg-d", 4, "partition")
    assert rh.is_suspicious("sg-d")
    old_clean = time.time() - (31 * 86400)
    assert rh.clear_if_clean("sg-d", old_clean)
    assert not rh.is_suspicious("sg-d")

if __name__ == "__main__":
    test_clean_history_quiet(); test_repeat_offender_tightened(); test_survives_restart(); test_clean_clears_suspicion()
    print("4/4 passed")
