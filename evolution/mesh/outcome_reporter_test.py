"""Tests for outcome_reporter."""

import hashlib

from evolution.mesh.outcome_reporter import (
    BrierLedgerEntry,
    OutcomeKind,
    OutcomePolarity,
    OutcomeReport,
    OutcomeReporter,
    OutcomeReporterMarkdown,
    OutcomeReporterResult,
    OutcomeReporterVerifier,
)


def make_report(program_id="prog-a", task_id="task-1", kind=OutcomeKind.TEST_PASS,
                confidence=0.8, evidence="all green", actor="staging-worker",
                timestamp=1000):
    return OutcomeReport(
        program_id=program_id,
        task_id=task_id,
        kind=kind,
        polarity=OutcomePolarity.NEUTRAL,  # computed by polarity_for
        confidence=confidence,
        evidence=evidence,
        actor=actor,
        timestamp=timestamp,
    )


def test_positive_kinds_map_correctly():
    for kind in (OutcomeKind.TEST_PASS, OutcomeKind.ATTESTATION_SEAL,
                 OutcomeKind.REFUTATION_SURVIVED, OutcomeKind.CHECKPOINT_RATIFIED):
        r = make_report(kind=kind)
        assert r.polarity_for() == OutcomePolarity.POSITIVE


def test_negative_kinds_map_correctly():
    for kind in (OutcomeKind.TEST_FAIL, OutcomeKind.REFUTATION_COLLAPSED,
                 OutcomeKind.CHECKPOINT_REJECTED):
        r = make_report(kind=kind)
        assert r.polarity_for() == OutcomePolarity.NEGATIVE


def test_entries_are_hash_chained():
    reporter = OutcomeReporter(prior_hash="genesis")
    result = reporter.report([
        make_report(task_id="t1", timestamp=100),
        make_report(task_id="t2", timestamp=200),
    ])
    assert len(result.entries) == 2
    assert result.entries[0].prior_hash == "genesis"
    assert result.entries[1].prior_hash == result.entries[0].entry_hash
    assert result.entries[0].entry_hash != result.entries[1].entry_hash


def test_ledger_hash_is_deterministic():
    reports = [make_report(task_id=f"t{i}", timestamp=1000 + i) for i in range(3)]
    r1 = OutcomeReporter().report(reports)
    r2 = OutcomeReporter().report(reports)
    assert r1.ledger_hash == r2.ledger_hash
    assert r1.ledger_hash == OutcomeReporter().report(reports).ledger_hash


def test_verifier_accepts_clean_ledger():
    result = OutcomeReporter().report([make_report(), make_report(task_id="t2", timestamp=200)])
    assert OutcomeReporterVerifier().verify(result) is True


def test_verifier_rejects_tampered_entry_hash():
    result = OutcomeReporter().report([make_report()])
    bad = BrierLedgerEntry(
        program_id=result.entries[0].program_id,
        task_id=result.entries[0].task_id,
        kind=result.entries[0].kind,
        polarity=result.entries[0].polarity,
        confidence=result.entries[0].confidence,
        evidence_hash=result.entries[0].evidence_hash,
        entry_hash="0" * 64,
        prior_hash=result.entries[0].prior_hash,
        timestamp=result.entries[0].timestamp,
    )
    tampered = OutcomeReporterResult(entries=(bad,), ledger_hash=result.ledger_hash)
    assert OutcomeReporterVerifier().verify(tampered) is False


def test_verifier_rejects_broken_chain():
    r1 = OutcomeReporter().report([make_report(task_id="t1", timestamp=100)])
    r2 = OutcomeReporter().report([make_report(task_id="t2", timestamp=200)])
    # splice r2's entry but keep r1's prior hash linkage claim
    spliced_entry = BrierLedgerEntry(
        program_id=r2.entries[0].program_id,
        task_id=r2.entries[0].task_id,
        kind=r2.entries[0].kind,
        polarity=r2.entries[0].polarity,
        confidence=r2.entries[0].confidence,
        evidence_hash=r2.entries[0].evidence_hash,
        entry_hash=r2.entries[0].entry_hash,
        prior_hash=r1.entries[0].entry_hash,  # false claim of linkage
        timestamp=r2.entries[0].timestamp,
    )
    broken = OutcomeReporterResult(
        entries=(r1.entries[0], spliced_entry),
        ledger_hash=r2.ledger_hash,
    )
    assert OutcomeReporterVerifier().verify(broken) is False


def test_counts_by_polarity():
    result = OutcomeReporter().report([
        make_report(kind=OutcomeKind.TEST_PASS),
        make_report(kind=OutcomeKind.TEST_FAIL, task_id="t2", timestamp=200),
        make_report(kind=OutcomeKind.ATTESTATION_SEAL, task_id="t3", timestamp=300),
    ])
    assert result.positive_count == 2
    assert result.negative_count == 1
    assert result.neutral_count == 0


def test_markdown_renderer_is_script_free():
    result = OutcomeReporter().report([make_report()])
    md = OutcomeReporterMarkdown().render(result)
    assert "<script" not in md.lower()
    assert "| prog-a |" in md
    assert "Ledger seal:" in md
    assert "```" not in md


def test_empty_report_produces_stable_ledger():
    result = OutcomeReporter().report([])
    assert result.entries == ()
    assert isinstance(result.ledger_hash, str)
    assert len(result.ledger_hash) == 64
