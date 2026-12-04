"""Test-as-Witness binding: CI test suites as legal evidence of module compliance.

Every module in evolution/mesh ships with a test file. This module binds each
passing test suite to the module it governs, producing a sealed WitnessRecord
that the constitution can cite as proof the module behaves as legislated.
Turning CI from a build gate into a legal witness.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class WitnessRecord:
    """A sealed attestation that a module's test suite passed."""
    module_path: str
    test_path: str
    suite_hash: str
    passed: int
    failed: int
    timestamp: str
    commit_sha: str
    verdict: str = "compliant"

    def payload_hash(self) -> str:
        payload = json.dumps(
            {
                "module_path": self.module_path,
                "test_path": self.test_path,
                "suite_hash": self.suite_hash,
                "passed": self.passed,
                "failed": self.failed,
                "timestamp": self.timestamp,
                "commit_sha": self.commit_sha,
                "verdict": self.verdict,
            },
            sort_keys=True,
        ).encode()
        return hashlib.sha256(payload).hexdigest()

    def seal(self, governance_key_sign) -> str:
        """Sign the witness record with the governance key. Returns signature."""
        return governance_key_sign(self.payload_hash())


class TestWitnessBinder:
    """Binds passing test suites to their modules as legal evidence."""

    def __init__(self):
        self.records: list[WitnessRecord] = []

    def bind(
        self,
        module_path: str,
        test_path: str,
        suite_source: str,
        passed: int,
        failed: int,
        commit_sha: str,
    ) -> WitnessRecord:
        if failed > 0:
            raise ValueError(
                f"Cannot witness {module_path}: {failed} test(s) failed"
            )
        suite_hash = hashlib.sha256(suite_source.encode()).hexdigest()
        record = WitnessRecord(
            module_path=module_path,
            test_path=test_path,
            suite_hash=suite_hash,
            passed=passed,
            failed=failed,
            timestamp=datetime.now(timezone.utc).isoformat(),
            commit_sha=commit_sha,
            verdict="compliant" if failed == 0 else "non-compliant",
        )
        self.records.append(record)
        return record

    def query_module(self, module_path: str) -> Optional[WitnessRecord]:
        """Return the most recent witness record for a module."""
        matches = [r for r in self.records if r.module_path == module_path]
        return matches[-1] if matches else None

    def all_compliant(self) -> bool:
        return all(r.verdict == "compliant" for r in self.records)

    def compliance_ratio(self) -> float:
        if not self.records:
            return 1.0
        compliant = sum(1 for r in self.records if r.verdict == "compliant")
        return compliant / len(self.records)
