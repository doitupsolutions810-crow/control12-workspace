from four_axis_brief import (
    BriefSealError,
    CandidateBrief,
    FourAxisBrief,
    FourAxisHeartbeat,
    MandateSnapshot,
)
from deliberation_latency import DeliberationTempo, TempoReading
from five_axis_brief import (
    FiveAxisBrief,
    FiveAxisBriefComposer,
    FiveAxisBriefMarkdownRenderer,
    FiveAxisBriefVerifier,
    TempoAxisReading,
)


def _candidate(cid="c-1", rank=1, score=0.8):
    return CandidateBrief(
        candidate_id=cid,
        rank=rank,
        continuation_score=score,
        reengagement_score=0.1,
        polling_restoration_score=0.1,
        seal_weight=1.0,
    )


def _base_brief(election_id="elec-1"):
    heartbeat = FourAxisHeartbeat(
        chamber_silence_active=False,
        unwitnessed_cycles_active=False,
        consecutive_unwitnessed=0,
        join_depth_truncated_count=0,
        full_ancestry_count=4,
        network_silence_active=False,
        last_digest_age_seconds=120.0,
        missed_digest_cycles=0,
    )
    mandate = MandateSnapshot(
        chamber_silence_weight=0.30,
        unwitnessed_cycle_weight=0.30,
        continuation_weight=0.30,
        reengagement_weight=0.05,
        polling_restoration_weight=0.05,
    )
    return FourAxisBrief(
        election_id=election_id,
        heartbeat=heartbeat,
        mandate=mandate,
        candidates=(_candidate(),),
    )


def _tempo(latency_seconds, amendment_hash="amd-hash-1"):
    return TempoReading(
        amendment_hash=amendment_hash,
        proposed_at="2026-12-04T12:00:00Z",
        sealed_at="2026-12-04T13:00:00Z" if latency_seconds == 3600 else "2026-12-07T12:00:00Z",
        latency_seconds=latency_seconds,
    )


def test_compose_without_tempo():
    base = _base_brief()
    composer = FiveAxisBriefComposer(base)
    brief = composer.compose()
    assert brief.tempo is None
    assert brief.verify()
    assert FiveAxisBriefVerifier.verify_matches_base(brief, base)


def test_compose_with_tempo():
    base = _base_brief()
    readings = [
        _tempo(3600, "amd-1"),
        _tempo(7200, "amd-2"),
    ]
    # fix sealed_at for second reading
    readings = [
        TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T13:00:00Z", latency_seconds=3600),
        TempoReading(amendment_hash="amd-2", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T14:00:00Z", latency_seconds=7200),
    ]
    composer = FiveAxisBriefComposer(base, readings)
    brief = composer.compose()
    assert brief.tempo is not None
    assert brief.tempo.mean_latency_seconds == 5400.0
    assert brief.tempo.max_latency_seconds == 7200.0
    assert brief.tempo.reading_count == 2
    assert brief.tempo.drag_count == 0
    assert brief.verify()


def test_drag_flag_fires():
    base = _base_brief()
    readings = [
        TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-08T12:00:00Z", latency_seconds=345600),
    ]
    composer = FiveAxisBriefComposer(base, readings)
    brief = composer.compose()
    assert brief.tempo.drag_count == 1
    assert brief.tempo.drag_ratio == 1.0
    assert DeliberationTempo.is_drag(readings[0])


def test_mixed_drag_ratio():
    base = _base_brief()
    readings = [
        TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T13:00:00Z", latency_seconds=3600),
        TempoReading(amendment_hash="amd-2", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-08T12:00:00Z", latency_seconds=345600),
    ]
    composer = FiveAxisBriefComposer(base, readings)
    brief = composer.compose()
    assert brief.tempo.drag_count == 1
    assert brief.tempo.reading_count == 2
    assert abs(brief.tempo.drag_ratio - 0.5) < 1e-9


def test_deterministic_seal():
    base = _base_brief()
    readings = [
        TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T13:00:00Z", latency_seconds=3600),
    ]
    b1 = FiveAxisBriefComposer(base, readings).compose()
    b2 = FiveAxisBriefComposer(base, readings).compose()
    assert b1.brief_hash == b2.brief_hash


def test_tempo_change_diverges_hash():
    base = _base_brief()
    r1 = [TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T13:00:00Z", latency_seconds=3600)]
    r2 = [TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T14:00:00Z", latency_seconds=7200)]
    h1 = FiveAxisBriefComposer(base, r1).compose().brief_hash
    h2 = FiveAxisBriefComposer(base, r2).compose().brief_hash
    assert h1 != h2


def test_verifier_acceptance():
    base = _base_brief()
    brief = FiveAxisBriefComposer(base).compose()
    assert FiveAxisBriefVerifier.verify(brief)


def test_tamper_detection():
    base = _base_brief()
    brief = FiveAxisBriefComposer(base).compose()
    object.__delattr__ = None  # guard
    tampered = FiveAxisBrief(base_brief=brief.base_brief, tempo=brief.tempo, brief_hash="0" * 64)
    assert not FiveAxisBriefVerifier.verify(tampered)


def test_empty_tempo_safety():
    base = _base_brief()
    brief = FiveAxisBriefComposer(base, []).compose()
    assert brief.tempo is None
    assert brief.verify()


def test_renderer_zero_script():
    base = _base_brief()
    readings = [
        TempoReading(amendment_hash="amd-1", proposed_at="2026-12-04T12:00:00Z", sealed_at="2026-12-04T13:00:00Z", latency_seconds=3600),
    ]
    brief = FiveAxisBriefComposer(base, readings).compose()
    text = FiveAxisBriefMarkdownRenderer.render(brief)
    assert "<script" not in text
    assert "Deliberation Tempo (Fifth Axis)" in text
    assert "3600" in text
    assert brief.brief_hash[:16] in text


def test_renderer_no_tempo_section():
    base = _base_brief()
    brief = FiveAxisBriefComposer(base).compose()
    text = FiveAxisBriefMarkdownRenderer.render(brief)
    assert "No tempo readings available" in text


def test_tempo_axis_negative_latency_rejected():
    try:
        TempoAxisReading(
            mean_latency_seconds=-1.0,
            max_latency_seconds=0.0,
            drag_count=0,
            reading_count=0,
            axis_seal="a" * 64,
        )
        assert False, "expected BriefSealError"
    except BriefSealError:
        pass


def test_drag_count_bounds():
    try:
        TempoAxisReading(
            mean_latency_seconds=100.0,
            max_latency_seconds=100.0,
            drag_count=2,
            reading_count=1,
            axis_seal="a" * 64,
        )
        assert False, "expected BriefSealError"
    except BriefSealError:
        pass
