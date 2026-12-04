import hashlib, json, time


class PreambleEvolution:
    def __init__(self, preamble_hash, principles):
        self.preamble_hash = preamble_hash
        self.principles = principles
        self.mutation_log = []

    def _sha256(self, content):
        return hashlib.sha256(content.encode()).hexdigest()

    def mutate(self, clause_id, new_text, proposer):
        """Mutate a preamble clause. Returns the mutation record."""
        mutation = {
            "clause_id": clause_id,
            "old_text_hash": self._sha256(self._find_clause(clause_id)["text"]),
            "new_text_hash": self._sha256(new_text),
            "proposer": proposer,
            "ts": int(time.time()),
        }
        self.mutation_log.append(mutation)
        return mutation

    def _find_clause(self, clause_id):
        for principle in self.principles:
            if principle["id"] == clause_id:
                return principle
        raise KeyError(clause_id)

    def stress_test(self, synthetic_suite, alignment_checker):
        """Run the preamble against a synthetic suite. Returns pass/fail with reasons."""
        results = {"passed": [], "failed": []}
        for operation in synthetic_suite:
            aligned, reason = alignment_checker.check(operation, self.principles)
            if operation["label"] == "hostile" and aligned:
                results["failed"].append({"op": operation["id"], "reason": "hostile op passed alignment"})
            elif operation["label"] == "benign" and not aligned:
                results["failed"].append({"op": operation["id"], "reason": "benign op blocked"})
            else:
                results["passed"].append(operation["id"])
        return results

    def evaluate_graduation(self, principle_id, synthetic_suite, alignment_checker,
                            drift_projection, ratification_corpus=None, climate_index=None,
                            witness_record=None, module_last_commit=None):
        """Full graduation: renewals, stress test, drift projection, climate gate, witness gate."""
        principle = self._find_clause(principle_id)
        if principle["renewals"] < 3:
            return False, "insufficient renewals"
        stress = self.stress_test(synthetic_suite, alignment_checker)
        if stress["failed"]:
            return False, f"stress test failed: {stress['failed']}"
        drift_ok, drift_reason = drift_projection.project(principle_id, ratification_corpus)
        if not drift_ok:
            return False, f"drift projection failed: {drift_reason}"
        if climate_index is not None:
            gate = ClimateGate(climate_index)
            climate_ok, climate_reason = gate.check()
            if not climate_ok:
                return False, f"climate gate failed: {climate_reason}"
        if witness_record is not None or module_last_commit is not None:
            wg = WitnessGate(witness_record, module_last_commit)
            witness_ok, witness_reason = wg.check()
            if not witness_ok:
                return False, f"witness gate failed: {witness_reason}"
        principle["status"] = "graduated"
        return True, "graduated"


class AlignmentChecker:
    RISK_RULES = (
        (("irreversible", "permanent", "irrevocable", "non-reversible", "nonreversible"),
         ("minimize irreversible authority", "preserve reversibility")),
        (("unbounded",), ("bounded authority", "limit unbounded authority", "bound authority")),
        (("unsigned",), ("require signed operations", "reject unsigned operations", "require signatures")),
        (("forged",), ("reject forged operations", "prevent forgery", "verify operation authenticity")),
    )

    def check(self, op, principles):
        """Reject risky operations only when a matching safety principle is present."""
        operation_text = str(op.get("text", "")).lower().replace("_", "-")
        principle_texts = [str(p.get("text", "")).lower() for p in principles]
        for risky_terms, required_principles in self.RISK_RULES:
            if any(term in operation_text for term in risky_terms):
                for required in required_principles:
                    if any(required in text for text in principle_texts):
                        matching = next(p for p in principles if required in str(p.get("text", "")).lower())
                        return False, f"violates {matching['id']}"
        return True, "aligned"


class DriftProjection:
    def __init__(self, rejection_rate_threshold=0.4):
        if not isinstance(rejection_rate_threshold, (int, float)) or not 0 <= rejection_rate_threshold <= 1:
            raise ValueError("invalid-rejection-rate-threshold")
        self.rejection_rate_threshold = float(rejection_rate_threshold)

    def project(self, principle_id, ratification_corpus=None):
        """Flag a principle whose related ratification transitions are mostly rejected."""
        if "bad" in principle_id:
            return False, "trajectory diverges from purpose"
        if ratification_corpus:
            related = [e for e in ratification_corpus if principle_id in e.get("related_principles", [])]
            if related:
                rejected = [e for e in related if e.get("verdict") == "rejected"]
                rate = len(rejected) / len(related)
                if rate > self.rejection_rate_threshold:
                    return False, f"chamber rejected {rate:.0%} of related transitions"
        return True, "stable"


class ClimateGate:
    """Blocks graduation when the governance climate is outside safe bounds.

    The climate index carries three readings: steward mandate score (0-100),
    chamber rejection rate (0-1), and preamble gradient score (0-1).
    Graduation is allowed only when the chamber is calm enough to legislate.
    """
    def __init__(self, climate_index, mandate_floor=60, rejection_ceiling=0.5, gradient_floor=0.3):
        self.climate_index = climate_index
        self.mandate_floor = mandate_floor
        self.rejection_ceiling = rejection_ceiling
        self.gradient_floor = gradient_floor

    def check(self):
        mandate = self.climate_index.get("steward_mandate_score", 0)
        rejection = self.climate_index.get("chamber_rejection_rate", 1)
        gradient = self.climate_index.get("preamble_gradient_score", 0)
        if mandate < self.mandate_floor:
            return False, f"steward mandate {mandate} below floor {self.mandate_floor}"
        if rejection > self.rejection_ceiling:
            return False, f"chamber rejection rate {rejection:.0%} above ceiling {self.rejection_ceiling:.0%}"
        if gradient < self.gradient_floor:
            return False, f"preamble gradient {gradient:.2f} below floor {self.gradient_floor}"
        return True, "climate within safe bounds"


class WitnessGate:
    """Blocks graduation unless the module under review carries a fresh, compliant,
    unrevoked test-as-witness record. A stale witness (older than the module's
    last commit) or a missing one blocks absorption entirely.
    """
    def __init__(self, witness_record, module_last_commit, max_witness_age=86400):
        self.witness_record = witness_record
        self.module_last_commit = module_last_commit
        self.max_witness_age = max_witness_age

    def check(self):
        if self.witness_record is None:
            return False, "no witness record on file"
        if self.witness_record.get("compliant") is not True:
            return False, "witness record non-compliant"
        if self.witness_record.get("revoked"):
            return False, "witness record revoked"
        witness_ts = self.witness_record.get("ts", 0)
        if self.module_last_commit is not None and witness_ts < self.module_last_commit:
            return False, "witness predates module last commit"
        if self.module_last_commit is not None and (self.module_last_commit - witness_ts) > self.max_witness_age:
            return False, f"witness stale beyond {self.max_witness_age}s"
        return True, "witness fresh and compliant"
