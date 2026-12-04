import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from self_repair import AttestEntry, AttestPipe, SelfRepair


def test_quarantine_on_corruption():
    pipe = AttestPipe()
    pipe.seal("cmd", {"v": 1})
    pipe.chain[0].data = None
    repair = SelfRepair(pipe)
    assert repair.quarantine("node-1") is True
    assert "node-1" in repair.quarantined
    print("PASS: quarantine on corruption")


def test_recover_from_healthy():
    broken = AttestPipe()
    broken.seal("cmd", {"v": 1})
    broken.chain[0].data = None
    healthy = AttestPipe()
    healthy.seal("cmd", {"v": 1})
    healthy.seal("cmd", {"v": 2})
    repair = SelfRepair(broken)
    repair.quarantine("node-1")
    assert repair.recover("node-1", healthy) is True
    assert broken.verify() and "node-1" not in repair.quarantined
    print("PASS: splice-and-re-verify from healthy peer")


def test_no_healthy_peer_refuses():
    pipe = AttestPipe()
    pipe.seal("cmd", {"v": 1})
    pipe.chain[0].data = None
    repair = SelfRepair(pipe)
    repair.quarantine("node-1")
    assert repair.recover("node-1", AttestPipe()) is False
    assert "node-1" in repair.quarantined
    print("PASS: no-healthy-peer refusal")


def test_missing_data_field_fails():
    pipe = AttestPipe()
    pipe.seal("cmd", {"v": 1})
    pipe.chain.append(AttestEntry("cmd", None, "genesis"))
    assert pipe.verify() is False
    print("PASS: missing-data-field rejection")


if __name__ == "__main__":
    test_quarantine_on_corruption()
    test_recover_from_healthy()
    test_no_healthy_peer_refuses()
    test_missing_data_field_fails()
    print("All 4 self-repair tests passed.")
