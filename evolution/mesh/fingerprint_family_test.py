import time

from fingerprint_family import FamilyIndex


def test_identical_shapes_cluster():
    index = FamilyIndex()
    first = index.observe("forged-cmd", "bad-sig", "peer-a")
    second = index.observe("forged-cmd", "bad-sig", "peer-a")
    assert first == second and len(index.families[first].members) == 2


def test_cross_prefix_variant_matches():
    index = FamilyIndex()
    first = index.observe("forged-cmd", "bad-sig", "peer-a")
    second = index.observe("forged-cmd", "bad-sig", "peer-b")
    assert first == second


def test_unrelated_op_spawns_new_family():
    index = FamilyIndex()
    first = index.observe("forged-cmd", "bad-sig", "peer-a")
    second = index.observe("backup", "routine", "peer-a")
    assert first != second and len(index.families) == 2


def test_window_purges_stale():
    index = FamilyIndex(window_hours=0)
    index.observe("forged-cmd", "bad-sig", "peer-a")
    time.sleep(0.01)
    index.observe("forged-cmd", "bad-sig", "peer-a")
    assert len(index.events) == 0


def test_status_reports_counts():
    index = FamilyIndex()
    index.observe("forged-cmd", "bad-sig", "peer-a")
    index.observe("forged-cmd", "bad-sig", "peer-a")
    status = index.status()
    assert list(status.values())[0]["members"] == 2


for test_fn in [
    test_identical_shapes_cluster,
    test_cross_prefix_variant_matches,
    test_unrelated_op_spawns_new_family,
    test_window_purges_stale,
    test_status_reports_counts,
]:
    test_fn()
    print(test_fn.__name__, "passed")
