from evolution.mesh.governance_node import AmendmentStatus
from evolution.mesh.amendment_subscription import SubscriptionRegistry


def test_hook_and_list():
    reg = SubscriptionRegistry()
    sub = reg.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    assert sub.subscriber_mesh == "mesh-beta"
    found = reg.subscribers_for("amd-1")
    assert len(found) == 1
    assert found[0].subscription_hash == sub.subscription_hash


def test_duplicate_hook_rejected():
    reg = SubscriptionRegistry()
    reg.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    try:
        reg.hook("mesh-beta", "amd-1", "2026-12-04T12:01:00Z")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_ping_delivers_to_subscribers():
    reg = SubscriptionRegistry()
    reg.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    reg.hook("mesh-gamma", "amd-1", "2026-12-04T12:00:00Z")
    pings = reg.ping("amd-1", AmendmentStatus.RATIFIED, "2026-12-04T13:00:00Z")
    assert len(pings) == 2
    for p in pings:
        assert p.status == AmendmentStatus.RATIFIED
        assert p.amendment_id == "amd-1"


def test_pings_for_subscriber():
    reg = SubscriptionRegistry()
    reg.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    reg.hook("mesh-beta", "amd-2", "2026-12-04T12:00:00Z")
    reg.ping("amd-1", AmendmentStatus.DELIBERATING, "2026-12-04T13:00:00Z")
    reg.ping("amd-2", AmendmentStatus.RATIFIED, "2026-12-04T14:00:00Z")
    mine = reg.pings_for("mesh-beta")
    assert len(mine) == 2


def test_unsubscribe():
    reg = SubscriptionRegistry()
    reg.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    regUnsubscribe = reg
    reg.unSubscribe("mesh-beta", "amd-1")
    assert reg.subscribers_for("amd-1") == []


def test_registry_seal_deterministic():
    r1 = SubscriptionRegistry()
    r2 = SubscriptionRegistry()
    r1.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    r2.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    assert r1.registry_seal == r2.registry_seal


def test_ping_no_subscribers_empty():
    reg = SubscriptionRegistry()
    assert reg.ping("amd-9", AmendmentStatus.PROPOSED, "2026-12-04T13:00:00Z") == []


def test_ping_hash_deterministic():
    reg = SubscriptionRegistry()
    reg.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    p1 = reg.ping("amd-1", AmendmentStatus.PROPOSED, "2026-12-04T13:00:00Z")
    reg2 = SubscriptionRegistry()
    reg2.hook("mesh-beta", "amd-1", "2026-12-04T12:00:00Z")
    p2 = reg2.ping("amd-1", AmendmentStatus.PROPOSED, "2026-12-04T13:00:00Z")
    assert p1[0].ping_hash == p2[0].ping_hash


def test_empty_registry_seal():
    reg = SubscriptionRegistry()
    assert len(reg.registry_seal) == 64
