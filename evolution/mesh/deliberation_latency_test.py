from evolution.mesh.governance_node import (
    AmendmentStatus,
    PreambleAmendment,
    RatificationReading,
)
from evolution.mesh.deliberation_latency import DeliberationTempo


def _amd():
    return PreambleAmendment(
        amendment_id="amd-1",
        proposer_mesh="mesh-alpha",
        clause_target="article-3",
        proposed_text="expanded quorum language",
        rationale="tighten border enforcement",
        proposed_at="2026-12-04T12:00:00Z",
    )


def _reading(sealed_at="2026-12-04T13:30:00Z"):
    amd = _amd()
    return RatificationReading(
        amendment_hash=amd.amendment_hash,
        status=AmendmentStatus.RATIFIED,
        accept_count=3,
        reject_count=0,
        abstain_count=0,
        quorum_met=True,
        sealed_at=sealed_at,
    )


def test_measure_latency():
    amd = _amd()
    reading = _reading()
    tempo = DeliberationTempo.measure(amd, reading)
    assert tempo.latency_seconds == 5400.0
    assert tempo.amendment_hash == amd.amendment_hash


def test_negative_latency_rejected():
    amd = _amd()
    reading = _reading(sealed_at="2026-12-04T11:00:00Z")
    try:
        DeliberationTempo.measure(amd, reading)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_tempo_hash_deterministic():
    t1 = DeliberationTempo.measure(_amd(), _reading())
    t2 = DeliberationTempo.measure(_amd(), _reading())
    assert t1.tempo_hash == t2.tempo_hash


def test_axis_seal():
    r1 = DeliberationTempo.measure(_amd(), _reading("2026-12-04T13:00:00Z"))
    r2 = DeliberationTempo.measure(_amd(), _reading("2026-12-04T14:00:00Z"))
    seal = DeliberationTempo.axis_seal([r1, r2])
    assert len(seal) == 64
    assert DeliberationTempo.axis_seal([r1, r2]) == seal


def test_tempo_binds_to_amendment():
    amd = _amd()
    reading = _reading()
    tempo = DeliberationTempo.measure(amd, reading)
    assert tempo.proposed_at == amd.proposed_at
    assert tempo.sealed_at == reading.sealed_at


def test_drag_flag_fires_above_threshold():
    amd = _amd()
    reading = _reading(sealed_at="2026-12-08T12:00:00Z")  # 4 days later
    tempo = DeliberationTempo.measure(amd, reading)
    assert DeliberationTempo.is_drag(tempo) is True


def test_drag_flag_silent_below_threshold():
    amd = _amd()
    reading = _reading(sealed_at="2026-12-04T14:00:00Z")  # 2 hours
    tempo = DeliberationTempo.measure(amd, reading)
    assert DeliberationTempo.is_drag(tempo) is False


def test_axis_seal_order_independent():
    r1 = DeliberationTempo.measure(_amd(), _reading("2026-12-04T13:00:00Z"))
    r2 = DeliberationTempo.measure(_amd(), _reading("2026-12-04T15:00:00Z"))
    assert DeliberationTempo.axis_seal([r1, r2]) == DeliberationTempo.axis_seal([r2, r1])


def test_empty_axis_seal():
    assert len(DeliberationTempo.axis_seal([])) == 64
