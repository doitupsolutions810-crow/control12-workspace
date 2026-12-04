from evolution.mesh.five_axis_brief import FiveAxisBrief, FourAxisBrief, FourAxisHeartbeat
from evolution.mesh.latency_weighted_mandate import (
    LatencyWeightedMandateReading,
    DeliberationDragFlag,
    StewardCandidate,
    WeightedCandidate,
)
from evolution.mesh.brief_mandate_binding import BriefMandateBinder, BriefMandateBinding, BindingRenderer


def _heartbeat():
    return FourAxisHeartbeat(
        chamber_silence_active=False,
        join_depth_truncated=False,
        unwitnessed_cycles=0,
        network_silence_active=False,
        last_digest_age_seconds=0,
    )


def _brief():
    base = FourAxisBrief(
        mesh_id="mesh-alpha",
        heartbeat=_heartbeat(),
        mandate_weights={"continuation": 0.4, "reengagement": 0.3, "polling": 0.3},
        sealed_at="2026-12-04T12:00:00Z",
    )
    return FiveAxisBrief(
        base_brief=base,
        tempo_readings=[],
        mean_latency=0.0,
        max_latency=0.0,
        drag_count=0,
        axis_seal="a" * 64,
        brief_hash="b" * 64,
    )


def _mandate():
    return LatencyWeightedMandateReading(
        mesh_id="mesh-alpha",
        drag_flag=DeliberationDragFlag(active=False, drag_ratio=0.0, max_latency_seconds=0.0),
        candidates=[
            WeightedCandidate(
                candidate=StewardCandidate(
                    mesh_id="mesh-a",
                    continuation_score=0.9,
                    reengagement_score=0.1,
                    polling_score=0.1,
                    latency_tightness_score=0.8,
                ),
                composite_score=0.5,
                rank=1,
            )
        ],
        mandate_hash="c" * 64,
        sealed_at="2026-12-04T12:00:00Z",
    )


def test_clean_binding():
    brief = _brief()
    mandate = _mandate()
    binding = BriefMandateBinder.bind(brief, mandate, "elec-1", "2026-12-04T13:00:00Z")
    assert binding.brief_hash == brief.brief_hash
    assert binding.mandate_hash == mandate.mandate_hash
    assert binding.election_id == "elec-1"
    assert len(binding.binding_hash) == 64


def test_empty_election_id_rejected():
    try:
        BriefMandateBinder.bind(_brief(), _mandate(), "", "2026-12-04T13:00:00Z")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_empty_sealed_at_rejected():
    try:
        BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_verify_accepts():
    brief = _brief()
    mandate = _mandate()
    binding = BriefMandateBinder.bind(brief, mandate, "elec-1", "2026-12-04T13:00:00Z")
    assert BriefMandateBinder.verify(binding, brief, mandate) is True


def test_verify_rejects_tampered_brief():
    brief = _brief()
    mandate = _mandate()
    binding = BriefMandateBinder.bind(brief, mandate, "elec-1", "2026-12-04T13:00:00Z")
    tampered = FiveAxisBrief(
        base_brief=brief.base_brief,
        tempo_readings=brief.tempo_readings,
        mean_latency=brief.mean_latency,
        max_latency=brief.max_latency,
        drag_count=brief.drag_count,
        axis_seal=brief.axis_seal,
        brief_hash="d" * 64,
    )
    assert BriefMandateBinder.verify(binding, tampered, mandate) is False


def test_verify_rejects_tampered_mandate():
    brief = _brief()
    mandate = _mandate()
    binding = BriefMandateBinder.bind(brief, mandate, "elec-1", "2026-12-04T13:00:00Z")
    tampered = LatencyWeightedMandateReading(
        mesh_id=mandate.mesh_id,
        drag_flag=mandate.drag_flag,
        candidates=mandate.candidates,
        mandate_hash="e" * 64,
        sealed_at=mandate.sealed_at,
    )
    assert BriefMandateBinder.verify(binding, brief, tampered) is False


def test_binding_hash_deterministic():
    b1 = BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "2026-12-04T13:00:00Z")
    b2 = BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "2026-12-04T13:00:00Z")
    assert b1.binding_hash == b2.binding_hash


def test_binding_hash_diverges_on_election_id():
    b1 = BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "2026-12-04T13:00:00Z")
    b2 = BriefMandateBinder.bind(_brief(), _mandate(), "elec-2", "2026-12-04T13:00:00Z")
    assert b1.binding_hash != b2.binding_hash


def test_renderer_contains_fields():
    binding = BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "2026-12-04T13:00:00Z")
    text = BindingRenderer.render(binding)
    assert "elec-1" in text
    assert "Brief-Mandate Binding" in text
    assert binding.binding_hash[:16] in text


def test_renderer_zero_script():
    binding = BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "2026-12-04T13:00:00Z")
    text = BindingRenderer.render(binding)
    assert "<script" not in text


def test_round_trip_dict():
    binding = BriefMandateBinder.bind(_brief(), _mandate(), "elec-1", "2026-12-04T13:00:00Z")
    d = {
        "brief_hash": binding.brief_hash,
        "mandate_hash": binding.mandate_hash,
        "election_id": binding.election_id,
        "sealed_at": binding.sealed_at,
    }
    rebuilt = BriefMandateBinding(**d)
    assert rebuilt.binding_hash == binding.binding_hash


def test_cross_brief_contamination_rejected():
    brief1 = _brief()
    brief2 = FiveAxisBrief(
        base_brief=brief1.base_brief,
        tempo_readings=brief1.tempo_readings,
        mean_latency=99.0,
        max_latency=99.0,
        drag_count=5,
        axis_seal="f" * 64,
        brief_hash="g" * 64,
    )
    mandate = _mandate()
    b1 = BriefMandateBinder.bind(brief1, mandate, "elec-1", "2026-12-04T13:00:00Z")
    b2 = BriefMandateBinder.bind(brief2, mandate, "elec-1", "2026-12-04T13:00:00Z")
    assert b1.binding_hash != b2.binding_hash
    assert BriefMandateBinder.verify(b1, brief2, mandate) is False
