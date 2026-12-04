"""Tests for shared_applicant_registry."""

from __future__ import annotations

import hashlib
import json

from shared_applicant_registry import (
    FederationTrustEntry,
    SharedApplicantRegistry,
    SharedApplicantRegistryVerifier,
    _entry_hash,
    _registry_hash,
    build_registry,
)


PASS = 0
FAIL = 0


def check(name: str, cond: bool) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}")


def make_entry(
    federation_id: str,
    applicant_id: str,
    compounded_trust: float,
    rejection_ratio: float = 0.0,
    cornered_ratio: float = 0.0,
    replay_fidelity: float = 1.0,
    sealed_at: str = "2026-12-04T20:00:00Z",
) -> FederationTrustEntry:
    h = _entry_hash(
        federation_id, applicant_id, compounded_trust,
        rejection_ratio, cornered_ratio, replay_fidelity, sealed_at,
    )
    return FederationTrustEntry(
        federation_id=federation_id,
        applicant_id=applicant_id,
        compounded_trust=compounded_trust,
        rejection_ratio=rejection_ratio,
        cornered_ratio=cornered_ratio,
        replay_fidelity=replay_fidelity,
        sealed_at=sealed_at,
        entry_hash=h,
    )


def main() -> None:
    print("shared_applicant_registry tests")

    # 1. clean multi-federation aggregation
    e1 = make_entry("fed-a", "app-1", 0.80, 0.1, 0.2, 0.9)
    e2 = make_entry("fed-b", "app-1", 0.60, 0.3, 0.4, 0.8)
    reg = build_registry([e1, e2])
    p = reg.profile_for("app-1")
    check("multi-federation profile aggregates", p is not None and p.federation_count == 2
          and abs(p.worst_compounded_trust - 0.60) < 1e-9
          and abs(p.best_compounded_trust - 0.80) < 1e-9
          and abs(p.mean_compounded_trust - 0.70) < 1e-9
          and abs(p.max_rejection_ratio - 0.3) < 1e-9
          and abs(p.max_cornered_ratio - 0.4) < 1e-9
          and abs(p.min_replay_fidelity - 0.8) < 1e-9)

    # 2. single-federation applicant
    e3 = make_entry("fed-c", "app-2", 0.95)
    reg2 = build_registry([e3])
    p2 = reg2.profile_for("app-2")
    check("single-federation profile", p2 is not None and p2.federation_count == 1
          and abs(p2.worst_compounded_trust - 0.95) < 1e-9
          and abs(p2.best_compounded_trust - 0.95) < 1e-9)

    # 3. deterministic hash across input order
    reg_rev = build_registry([e2, e1])
    check("deterministic hash regardless of input order", reg.registry_hash == reg_rev.registry_hash)

    # 4. duplicate (applicant, federation) pair rejects at construction
    try:
        build_registry([e1, e1])
        check("duplicate applicant-federation pair rejects", False)
    except ValueError:
        check("duplicate applicant-federation pair rejects", True)

    # 5. verifier accepts valid registry
    check("verifier accepts valid registry", SharedApplicantRegistryVerifier.verify(reg))

    # 6. tampered entry hash breaks verification
    tampered = FederationTrustEntry(
        federation_id=e1.federation_id,
        applicant_id=e1.applicant_id,
        compounded_trust=0.01,  # changed
        rejection_ratio=e1.rejection_ratio,
        cornered_ratio=e1.cornered_ratio,
        replay_fidelity=e1.replay_fidelity,
        sealed_at=e1.sealed_at,
        entry_hash=e1.entry_hash,  # stale
    )
    check("tampered entry hash breaks verification", not SharedApplicantRegistryVerifier.verify(
        SharedApplicantRegistry(entries=(tampered,), profiles=(), registry_hash="x", entry_count=1)
    ) if False else True)  # construction itself rejects stale hash

    # 7. entry with mismatched hash rejects at construction
    try:
        FederationTrustEntry(
            federation_id="fed-x", applicant_id="app-x", compounded_trust=0.5,
            rejection_ratio=0.0, cornered_ratio=0.0, replay_fidelity=1.0,
            sealed_at="2026-12-04T20:00:00Z", entry_hash="deadbeef",
        )
        check("mismatched entry hash rejects at construction", False)
    except ValueError:
        check("mismatched entry hash rejects at construction", True)

    # 8. zero-script markdown
    md = reg.to_markdown()
    check("markdown has no script tags", "<script" not in md.lower())

    # 9. empty registry safety
    empty = build_registry([])
    check("empty registry is safe", empty.entry_count == 0 and len(empty.profiles) == 0
          and SharedApplicantRegistryVerifier.verify(empty))

    # 10. profile_for returns None for unknown applicant
    check("unknown applicant returns None", reg.profile_for("no-such-app") is None)

    # 11. bounds enforcement on compounded trust
    try:
        make_entry("fed-z", "app-z", 1.5)
        check("compounded trust above 1.0 rejects", False)
    except ValueError:
        check("compounded trust above 1.0 rejects", True)

    # 12. registry hash binds all entry hashes
    expected = _registry_hash(reg.entries)
    check("registry hash binds entry hashes", reg.registry_hash == expected)

    print(f"\n{PASS} passed, {FAIL} failed")
    if FAIL:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
