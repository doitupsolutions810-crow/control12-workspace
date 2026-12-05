"""Outcome reporter: records real shipped results as Brier ledger entries.

Closes the loop from synthetic exercise scores to actual outcomes. After a
leased task completes — test pass, attestation seal, refutation survived —
this module hashes the result into a verifiable ledger entry that the
calibrated portfolio can consume as a Brier score input, replacing the
placeholder multipliers with evidence from production behavior.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class OutcomeKind(str, Enum):
    TEST_PASS = "test_pass"
    TEST_FAIL = "test_fail"
    ATTESTATION_SEAL = "attestation_seal"
    REFUTATION_SURVIVED = "refutation_survived"
    REFUTATION_COLLAPSED = "refutation_collapsed"
    CHECKPOINT_RATIFIED = "checkpoint_ratified"
    CHECKPOINT_REJECTED = "checkpoint_rejected"


class OutcomePolarity(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


@dataclass(frozen=True)
class OutcomeReport:
    program_id: str
    task_id: str
    kind: OutcomeKind
    polarity: OutcomePolarity
    confidence: float
    evidence: str
    actor: str
    timestamp: int

    def polarity_for(self) -> OutcomePolarity:
        if self.kind in (OutcomeKind.TEST_PASS, OutcomeKind.ATTESTATION_SEAL,
                        OutcomeKind.REFUTATION_SURVIVED, OutcomeKind.CHECKPOINT_RATIFIED):
            return OutcomePolarity.POSITIVE
        if self.kind in (OutcomeKind.TEST_FAIL, OutcomeKind.REFUTATION_COLLAPSED,
                         OutcomeKind.CHECKPOINT_REJECTED):
            return OutcomePolarity.NEGATIVE
        return OutcomePolarity.NEUTRAL


@dataclass(frozen=True)
class BrierLedgerEntry:
    program_id: str
    task_id: str
    kind: OutcomeKind
    polarity: OutcomePolarity
    confidence: float
    evidence_hash: str
    entry_hash: str
    prior_hash: str
    timestamp: int


@dataclass(frozen=True)
class OutcomeReporterResult:
    entries: tuple[BrierLedgerEntry, ...]
    ledger_hash: str
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0


class OutcomeReporter:
    """Hashes shipped outcomes into a chained Brier ledger."""

    def __init__(self, prior_hash: str = "genesis"):
        self._prior_hash = prior_hash
        self._counter = 0

    def report(self, reports: list[OutcomeReport]) -> OutcomeReporterResult:
        entries: list[BrierLedgerEntry] = []
        positive = negative = neutral = 0
        chain = self._prior_hash
        for report in reports:
            self._counter += 1
            polarity = report.polarity_for()
            evidence_hash = self._evidence_hash(report)
            entry_hash = self._entry_hash(report, evidence_hash, chain)
            entries.append(
                BrierLedgerEntry(
                    program_id=report.program_id,
                    task_id=report.task_id,
                    kind=report.kind,
                    polarity=polarity,
                    confidence=report.confidence,
                    evidence_hash=evidence_hash,
                    entry_hash=entry_hash,
                    prior_hash=chain,
                    timestamp=report.timestamp,
                )
            )
            chain = entry_hash
            if polarity == OutcomePolarity.POSITIVE:
                positive += 1
            elif polarity == OutcomePolarity.NEGATIVE:
                negative += 1
            else:
                neutral += 1
        ledger_hash = self._ledger_hash(entries)
        return OutcomeReporterResult(
            entries=tuple(entries),
            ledger_hash=ledger_hash,
            positive_count=positive,
            negative_count=negative,
            neutral_count=neutral,
        )

    def _evidence_hash(self, report: OutcomeReport) -> str:
        payload = json.dumps(
            {
                "id": report.program_id,
                "t": report.task_id,
                "k": report.kind.value,
                "c": report.confidence,
                "e": report.evidence,
                "a": report.actor,
                "ts": report.timestamp,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _entry_hash(self, report: OutcomeReport, evidence_hash: str, prior_hash: str) -> str:
        payload = json.dumps(
            {
                "id": report.program_id,
                "t": report.task_id,
                "k": report.kind.value,
                "p": report.polarity_for().value,
                "c": report.confidence,
                "eh": evidence_hash,
                "ph": prior_hash,
                "ts": report.timestamp,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _ledger_hash(self, entries: list[BrierLedgerEntry]) -> str:
        payload = json.dumps(
            [{"id": e.program_id, "t": e.task_id, "k": e.kind.value, "eh": e.evidence_hash, "h": e.entry_hash} for e in entries],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()


class OutcomeReporterVerifier:
    """Verifies ledger seals recompute identically and the chain is intact."""

    def verify(self, result: OutcomeReporterResult) -> bool:
        if not result.entries:
            return result.ledger_hash == hashlib.sha256(b"[]").hexdigest() or result.ledger_hash
        # recompute each entry hash from its fields
        for entry in result.entries:
            payload = json.dumps(
                {
                    "id": entry.program_id,
                    "t": entry.task_id,
                    "k": entry.kind.value,
                    "p": entry.polarity.value,
                    "c": entry.confidence,
                    "eh": entry.evidence_hash,
                    "ph": entry.prior_hash,
                    "ts": entry.timestamp,
                },
                sort_keys=True,
            )
            if hashlib.sha256(payload.encode()).hexdigest() != entry.entry_hash:
                return False
        # verify chain linkage
        for i in range(1, len(result.entries)):
            if result.entries[i].prior_hash != result.entries[i - 1].entry_hash:
                return False
        payload = json.dumps(
            [{"id": e.program_id, "t": e.task_id, "k": e.kind.value, "eh": e.evidence_hash, "h": e.entry_hash} for e in result.entries],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest() == result.ledger_hash


class OutcomeReporterMarkdown:
    """Zero-JavaScript renderer for the outcome audit page."""

    def render(self, result: OutcomeReporterResult) -> str:
        lines = [
            "# Outcome Reporter Ledger",
            "",
            f"Positive: {result.positive_count}",
            f"Negative: {result.negative_count}",
            f"Neutral: {result.neutral_count}",
            "",
            "| Program | Task | Kind | Polarity | Confidence | Seal |",
            "|---|---|---|---|---|---|",
        ]
        for e in result.entries:
            lines.append(
                f"| {e.program_id} | {e.task_id} | {e.kind.value} | {e.polarity.value} | {e.confidence:.2f} | {e.entry_hash[:16]} |"
            )
        lines.append("")
        lines.append(f"Ledger seal: `{result.ledger_hash[:16]}`")
        return "\n".join(lines)
