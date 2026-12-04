import hashlib
import json
import pytest

from anchor_polling_attestation import (
    AttestationReceipt,
    AttestationReceiptError,
    DuplicatePollError,
    PollIntervalError,
    PollResponse,
    PollSchedule,
    PollingAndAttestationLoop,
    PollingError,
)


def _response_hash(mesh_id, anchor_hash, dossier_tip, chapter_hash, status, polled_at):
    return hashlib.sha256(
        json.dumps(
            {
                "mesh_id": mesh_id,
                "anchor_hash": anchor_hash,
                "dossier_tip": dossier_tip,
                "chapter_hash": chapter_hash,
                "verification_status": status,
                "polled_at": polled_at,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


VALID_HASH = "a" * 64
TIP = "b" * 64
CHAPTER = "c" * 64


def make_response(mesh_id="mesh-alpha", anchor=VALID_HASH, tip=TIP, chapter=CHAPTER,
                  status="valid", polled_at="2026-12-04T21:00:00Z"):
    return PollResponse(
        mesh_id=mesh_id,
        anchor_hash=anchor,
        dossier_tip=tip,
        chapter_hash=chapter,
        verification_status=status,
        polled_at=polled_at,
        response_hash=_response_hash(mesh_id, anchor, tip, chapter, status, polled_at),
    )


def make_schedule(mesh_id="mesh-alpha", anchor=VALID_HASH, interval=300):
    return PollSchedule(
        mesh_id=mesh_id,
        endpoint="https://preamble.example/anchor/" + anchor,
        interval_seconds=interval,
        anchor_hash=anchor,
    )


class TestPollSchedule:
    def test_valid_schedule_seals(self):
        s = make_schedule()
        assert len(s.schedule_hash) == 64

    def test_interval_below_minimum_rejects(self):
        with pytest.raises(PollIntervalError):
            make_schedule(interval=30)

    def test_non_https_endpoint_rejects(self):
        with pytest.raises(PollingError):
            PollSchedule("m", "http://x", 300, VALID_HASH)

    def test_bad_anchor_hash_rejects(self):
        with pytest.raises(PollingError):
            make_schedule(anchor="zz")

    def test_deterministic_schedule_hash(self):
        assert make_schedule().schedule_hash == make_schedule().schedule_hash


class TestPollResponse:
    def test_valid_response_round_trips(self):
        r = make_response()
        assert r.verification_status == "valid"

    def test_tampered_response_hash_rejects(self):
        r = make_response()
        with pytest.raises(PollingError):
            PollResponse(
                mesh_id=r.mesh_id,
                anchor_hash=r.anchor_hash,
                dossier_tip=r.dossier_tip,
                chapter_hash=r.chapter_hash,
                verification_status=r.verification_status,
                polled_at=r.polled_at,
                response_hash="0" * 64,
            )

    def test_invalid_status_rejects(self):
        with pytest.raises(PollingError):
            make_response(status="maybe")


class TestAttestationReceipt:
    def test_receipt_seals_from_response(self):
        r = make_response()
        rec = AttestationReceipt.from_response(r, witness_mesh="mesh-beta")
        assert len(rec.receipt_hash) == 64
        assert rec.witness_mesh == "mesh-beta"

    def test_receipt_hash_deterministic(self):
        r = make_response()
        a = AttestationReceipt.from_response(r, "mesh-beta")
        b = AttestationReceipt.from_response(r, "mesh-beta")
        assert a.receipt_hash == b.receipt_hash

    def test_receipt_hash_differs_by_witness(self):
        r = make_response()
        a = AttestationReceipt.from_response(r, "mesh-beta")
        b = AttestationReceipt.from_response(r, "mesh-gamma")
        assert a.receipt_hash != b.receipt_hash


class TestPollingAndAttestationLoop:
    def test_single_poll_records_receipt(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(), make_response())
        assert len(loop.receipts) == 1

    def test_duplicate_poll_from_same_mesh_rejects(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(), make_response())
        with pytest.raises(DuplicatePollError):
            loop.ingest(make_schedule(), make_response(polled_at="2026-12-04T21:05:00Z"))

    def test_two_meshes_polling_same_anchor_aggregate(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(mesh_id="mesh-alpha"), make_response(mesh_id="mesh-alpha"))
        loop.ingest(make_schedule(mesh_id="mesh-beta"), make_response(mesh_id="mesh-beta"))
        reading = loop.reading(VALID_HASH)
        assert reading["poll_count"] == 2
        assert reading["receipt_count"] == 2

    def test_mismatched_anchor_in_response_rejects(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        with pytest.raises(PollingError):
            loop.ingest(make_schedule(), make_response(anchor="d" * 64))

    def test_invalid_verification_status_flagged(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(), make_response(status="invalid"))
        reading = loop.reading(VALID_HASH)
        assert reading["invalid_count"] == 1

    def test_reading_hash_deterministic(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(mesh_id="mesh-alpha"), make_response(mesh_id="mesh-alpha"))
        loop.ingest(make_schedule(mesh_id="mesh-beta"), make_response(mesh_id="mesh-beta"))
        r1 = loop.reading(VALID_HASH)
        r2 = loop.reading(VALID_HASH)
        assert r1["reading_hash"] == r2["reading_hash"]

    def test_markdown_renderer_zero_script(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(), make_response())
        md = loop.render_markdown(VALID_HASH)
        assert "<script" not in md
        assert "mesh-alpha" in md

    def test_empty_loop_reading_safe(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        reading = loop.reading(VALID_HASH)
        assert reading["poll_count"] == 0

    def test_verifier_accepts_valid_loop(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(), make_response())
        assert loop.verify() is True

    def test_verifier_rejects_tampered_receipt(self):
        loop = PollingAndAttestationLoop(witness_mesh="mesh-witness")
        loop.ingest(make_schedule(), make_response())
        loop._tamper_for_test()  # type: ignore
        assert loop.verify() is False
