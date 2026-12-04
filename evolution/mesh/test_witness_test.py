"""Tests for the test-as-witness binding module."""

import hashlib

from test_witness import TestWitnessBinder, WitnessRecord


FAKE_KEY = lambda h: "sig-" + h[:8]


def test_clean_suite_produces_compliant_witness():
    binder = TestWitnessBinder()
    record = binder.bind(
        module_path="evolution/mesh/preamble_evolution.py",
        test_path="evolution/mesh/preamble_evolution_test.py",
        suite_source="def test_clean(): assert True\n",
        passed=4,
        failed=0,
        commit_sha="abc123",
    )
    assert record.verdict == "compliant"
    assert record.passed == 4
    assert record.failed == 0
    sig = record.seal(FAKE_KEY)
    assert sig.startswith("sig-")
    assert len(record.payload_hash()) == 64


def test_failing_suite_refuses_to_witness():
    binder = TestWitnessBinder()
    try:
        binder.bind(
            module_path="evolution/mesh/broken.py",
            test_path="evolution/mesh/broken_test.py",
            suite_source="def test_broken(): assert False\n",
            passed=2,
            failed=1,
            commit_sha="def456",
        )
        assert False, "Should have raised"
    except ValueError as e:
        assert "1 test(s) failed" in str(e)


def test_query_returns_most_recent_record():
    binder = TestWitnessBinder()
    binder.bind("m.py", "m_test.py", "src1", 3, 0, "c1")
    binder.bind("m.py", "m_test.py", "src2", 5, 0, "c2")
    latest = binder.query_module("m.py")
    assert latest.passed == 5
    assert latest.commit_sha == "c2"


def test_compliance_ratio_tracks_fleet_health():
    binder = TestWitnessBinder()
    binder.bind("a.py", "a_test.py", "s", 2, 0, "c1")
    binder.bind("b.py", "b_test.py", "s", 2, 0, "c2")
    try:
        binder.bind("c.py", "c_test.py", "s", 1, 1, "c3")
    except ValueError:
        pass
    assert binder.compliance_ratio() == 1.0
    assert binder.all_compliant() is True


def test_witness_record_hash_is_deterministic():
    r1 = WitnessRecord(
        module_path="x.py", test_path="x_test.py", suite_hash="h1",
        passed=1, failed=0, timestamp="2026-01-01T00:00:00+00:00",
        commit_sha="c1",
    )
    r2 = WitnessRecord(
        module_path="x.py", test_path="x_test.py", suite_hash="h1",
        passed=1, failed=0, timestamp="2026-01-01T00:00:00+00:00",
        commit_sha="c1",
    )
    assert r1.payload_hash() == r2.payload_hash()
    r2.passed = 2
    assert r1.payload_hash() != r2.payload_hash()
