"""Tests for the seal-chain tip-hash pin."""

import hashlib
import json

from tip_hash_pin import (
    MinimalAdoptionHandshake,
    TipHashPin,
    TipHashPinError,
    TipHashPinRecord,
    TipHashPinVerifier,
)


CANONICAL_TIP = "a" * 64
BOOTSTRAP_SOURCE = "bootstrap.federation.example"
NODE_ID = "node-7f3a"


def test_matching_tip_allows_boot():
    hs = MinimalAdoptionHandshake(CANONICAL_TIP, BOOTSTRAP_SOURCE)
    record = hs.attempt(NODE_ID, provided_tip_hash=CANONICAL_TIP)
    assert record.decision == "boot_allowed"
    assert TipHashPinVerifier.verify_record(record)


def test_mismatched_tip_refuses_boot():
    hs = MinimalAdoptionHandshake(CANONICAL_TIP, BOOTSTRAP_SOURCE)
    record = hs.attempt(NODE_ID, provided_tip_hash="b" * 64)
    assert record.decision == "boot_refused"
    assert TipHashPinVerifier.verify_record(record)


def test_no_pin_provided_allows_boot():
    hs = MinimalAdoptionHandshake(CANONICAL_TIP, BOOTSTRAP_SOURCE)
    record = hs.attempt(NODE_ID)
    assert record.decision == "boot_allowed"
    assert record.provided_tip_hash is None


def test_pin_record_hash_is_deterministic():
    r1 = TipHashPinRecord(
        node_id=NODE_ID,
        provided_tip_hash=CANONICAL_TIP,
        remote_genome_tip_hash=CANONICAL_TIP,
        bootstrap_source=BOOTSTRAP_SOURCE,
        decision="boot_allowed",
    )
    r2 = TipHashPinRecord(
        node_id=NODE_ID,
        provided_tip_hash=CANONICAL_TIP,
        remote_genome_tip_hash=CANONICAL_TIP,
        bootstrap_source=BOOTSTRAP_SOURCE,
        decision="boot_allowed",
    )
    assert r1.pin_hash == r2.pin_hash


def test_tampered_record_fails_verification():
    record = TipHashPinRecord(
        node_id=NODE_ID,
        provided_tip_hash=CANONICAL_TIP,
        remote_genome_tip_hash=CANONICAL_TIP,
        bootstrap_source=BOOTSTRAP_SOURCE,
        decision="boot_allowed",
    )
    record.pin_hash = "0" * 64
    assert not TipHashPinVerifier.verify_record(record)


def test_empty_remote_tip_raises():
    try:
        TipHashPin(provided_tip_hash=None, remote_genome_tip_hash="", bootstrap_source=BOOTSTRAP_SOURCE, node_id=NODE_ID)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_pin_active_flag():
    with_pin = TipHashPin(provided_tip_hash=CANONICAL_TIP, remote_genome_tip_hash=CANONICAL_TIP, bootstrap_source=BOOTSTRAP_SOURCE, node_id=NODE_ID)
    without_pin = TipHashPin(provided_tip_hash=None, remote_genome_tip_hash=CANONICAL_TIP, bootstrap_source=BOOTSTRAP_SOURCE, node_id=NODE_ID)
    assert with_pin.pin_active is True
    assert without_pin.pin_active is False


def test_record_round_trips_as_dict():
    record = TipHashPinRecord(
        node_id=NODE_ID,
        provided_tip_hash=CANONICAL_TIP,
        remote_genome_tip_hash=CANONICAL_TIP,
        bootstrap_source=BOOTSTRAP_SOURCE,
        decision="boot_allowed",
    )
    d = record.to_dict()
    assert d["pin_hash"] == record.pin_hash
    assert d["decision"] == "boot_allowed"
    assert "node_id" in d
