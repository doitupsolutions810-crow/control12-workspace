from evolution.mesh.governance_node import (
    AmendmentStatus,
    PreambleAmendment,
    RatificationReading,
)
from evolution.mesh.amendment_docket import PublicDocket, DocketRenderer, DocketVerifier


def _amendment(aid="amd-1"):
    return PreambleAmendment(
        amendment_id=aid,
        proposer_mesh="mesh-alpha",
        clause_target="article-3",
        proposed_text="expanded quorum language",
        rationale="tighten border enforcement",
        proposed_at="2026-12-04T12:00:00Z",
    )


def test_file_and_retrieve():
    docket = PublicDocket()
    amd = _amendment()
    entry = docket.file(amd)
    assert entry.status == AmendmentStatus.PROPOSED
    assert docket.get("amd-1").amendment.amendment_hash == amd.amendment_hash


def test_duplicate_file_rejected():
    docket = PublicDocket()
    docket.file(_amendment())
    try:
        docket.file(_amendment())
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_update_with_reading():
    docket = PublicDocket()
    amd = _amendment()
    docket.file(amd)
    reading = RatificationReading(
        amendment_hash=amd.amendment_hash,
        status=AmendmentStatus.RATIFIED,
        accept_count=3,
        reject_count=0,
        abstain_count=0,
        quorum_met=True,
        sealed_at="2026-12-04T13:00:00Z",
    )
    entry = docket.update("amd-1", AmendmentStatus.RATIFIED, reading)
    assert entry.status == AmendmentStatus.RATIFIED
    assert entry.reading.reading_hash == reading.reading_hash


def test_by_status_filter():
    docket = PublicDocket()
    docket.file(_amendment("amd-1"))
    docket.file(_amendment("amd-2"))
    proposed = docket.by_status(AmendmentStatus.PROPOSED)
    assert len(proposed) == 2
    docket.update("amd-2", AmendmentStatus.DELIBERATING)
    proposed = docket.by_status(AmendmentStatus.PROPOSED)
    deliberating = docket.by_status(AmendmentStatus.DELIBERATING)
    assert len(proposed) == 1
    assert len(deliberating) == 1


def test_docket_seal_deterministic():
    d1 = PublicDocket()
    d2 = PublicDocket()
    d1.file(_amendment("amd-1"))
    d2.file(_amendment("amd-1"))
    assert d1.docket_seal == d2.docket_seal


def test_renderer_contains_fields():
    docket = PublicDocket()
    docket.file(_amendment())
    text = DocketRenderer.render(docket)
    assert "Public Amendment Docket" in text
    assert "amd-1" in text
    assert "mesh-alpha" in text
    assert "proposed" in text
    assert docket.docket_seal[:16] in text


def test_missing_get_raises():
    docket = PublicDocket()
    try:
        docket.get("nope")
        assert False, "expected KeyError"
    except KeyError:
        pass


def test_verifier_accepts_clean_docket():
    docket = PublicDocket()
    docket.file(_amendment())
    assert DocketVerifier.verify(docket) is True


def test_verifier_rejects_tampered_entry():
    docket = PublicDocket()
    docket.file(_amendment())
    # Tamper: replace entry with one whose hash won't recompute identically
    original = docket.get("amd-1")
    tampered = DocketEntry(
        amendment=original.amendment,
        status=AmendmentStatus.RATIFIED,  # changed status
        reading=original.reading,
    )
    docket._entries["amd-1"] = tampered
    assert DocketVerifier.verify(docket) is False


def test_empty_docket_seal():
    docket = PublicDocket()
    assert len(docket.docket_seal) == 64
    assert DocketRenderer.render(docket) != ""
