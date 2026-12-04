import hashlib
import json
import time
import unittest

from self_auditing_flag import (
    AuditFlag,
    GrowthSignal,
    SelfAuditingFlag,
    VerificationSignal,
)


class TestSelfAuditingFlag(unittest.TestCase):
    def setUp(self):
        self.auditor = SelfAuditingFlag()
        now = time.time()
        self.growth = [
            GrowthSignal("node-a", now - 86400, 3, 10),
            GrowthSignal("node-b", now - 172800, 2, 5),
            GrowthSignal("node-c", now - 259200, 4, 2),
        ]
        self.verification = [
            VerificationSignal("node-a", True, True, True),
            VerificationSignal("node-b", True, True, True),
        ]

    def test_clean_growth_passes(self):
        flags = self.auditor.evaluate(self.growth[:2], self.verification)
        self.assertEqual(len(flags), 0)

    def test_growth_outpacing_triggers_high_flag(self):
        flags = self.auditor.evaluate(self.growth, self.verification)
        types = [f.flag_type for f in flags]
        self.assertIn("growth_outpacing_verification", types)
        high = [f for f in flags if f.severity == "high"]
        self.assertEqual(len(high), 1)

    def test_unverified_admission_flagged(self):
        flags = self.auditor.evaluate(self.growth, self.verification)
        types = [f.flag_type for f in flags]
        self.assertIn("unverified_admission", types)

    def test_verification_below_floor_critical(self):
        growth = [GrowthSignal(f"node-{i}", time.time(), 1, 1) for i in range(10)]
        verification = [VerificationSignal(f"node-{i}", False, False, False) for i in range(2)]
        flags = self.auditor.evaluate(growth, verification)
        critical = [f for f in flags if f.severity == "critical"]
        self.assertEqual(len(critical), 1)
        self assertEqual(critical[0].flag_type, "verification_below_floor")

    def test_ratification_blocked_by_critical(self):
        growth = [GrowthSignal(f"node-{i}", time.time(), 1, 1) for i in range(10)]
        verification = [VerificationSignal(f"node-{i}", False, False, False) for i in range(2)]
        flags = self.auditor.evaluate(growth, verification)
        self.assertFalse(self.auditor.ratification_eligible(flags))

    def test_ratification_allowed_without_critical(self):
        flags = self.auditor.evaluate(self.growth[:2], self.verification)
        self.assertTrue(self.auditor.ratification_eligible(flags))

    def test_seal_deterministic(self):
        flags = self.auditor.evaluate(self.growth[:2], self.verification)
        seal_a = self.auditor.seal_flags(flags)
        seal_b = self.auditor.seal_flags(flags)
        self.assertEqual(seal_a, seal_b)

    def test_stale_lineage_flag(self):
        growth = [GrowthSignal("node-x", time.time(), 5, 120)]
        verification = [VerificationSignal("node-x", True, True, True)]
        flags = self.auditor.evaluate(growth, verification)
        types = [f.flag_type for f in flags]
        self.assertIn("stale_lineage_with_fresh_witness", types)


if __name__ == "__main__":
    unittest.main()
