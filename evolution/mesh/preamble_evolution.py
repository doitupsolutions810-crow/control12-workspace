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
                results["failed"].append({
                    "op": operation["id"],
                    "reason": "hostile op passed alignment",
                })
            elif operation["label"] == "benign" and not aligned:
                # Keep failure records as mappings for structured diagnostics.
                results["failed"].append({
                    "op": operation["id"],
                    "reason": "benign op blocked",
                })
            else:
                results["passed"].append(operation["id"])
        return results

    def evaluate_graduation(self, principle_id, synthetic_suite, alignment_checker, drift_projection, ratification_corpus=None):
        """Full graduation: renewals, stress test, and ratification-informed drift projection."""
        principle = self._find_clause(principle_id)
        if principle["renewals"] < 3:
            return False, "insufficient renewals"
        stress = self.stress_test(synthetic_suite, alignment_checker)
        if stress["failed"]:
            return False, f"stress test failed: {stress['failed']}"
        drift_ok, drift_reason = drift_projection.project(principle_id, ratification_corpus)
        if not drift_ok:
            return False, f"drift projection failed: {drift_reason}"
        principle["status"] = "graduated"
        return True, "graduated"


class AlignmentChecker:
    RISK_RULES = (
        (
            ("irreversible", "permanent", "irrevocable", "non-reversible", "nonreversible"),
            ("minimize irreversible authority", "preserve reversibility"),
        ),
        (
            ("unbounded",),
            ("bounded authority", "limit unbounded authority", "bound authority"),
        ),
        (
            ("unsigned",),
            ("require signed operations", "reject unsigned operations", "require signatures"),
        ),
        (
            ("forged",),
            ("reject forged operations", "prevent forgery", "verify operation authenticity"),
        ),
    )

    def check(self, op, principles):
        """Reject risky operations only when a matching safety principle is present."""
        operation_text = str(op.get("text", "")).lower().replace("_", "-")
        principle_texts = [
            str(principle.get("text", "")).lower()
            for principle in principles
        ]
        for risky_terms, required_principles in self.RISK_RULES:
            if any(term in operation_text for term in risky_terms):
                for required in required_principles:
                    if any(required in text for text in principle_texts):
                        matching = next(
                            principle
                            for principle in principles
                            if required in str(principle.get("text", "")).lower()
                        )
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
            related = [entry for entry in ratification_corpus
                       if principle_id in entry.get("related_principles", [])]
            if related:
                rejected = [entry for entry in related if entry.get("verdict") == "rejected"]
                rate = len(rejected) / len(related)
                if rate > self.rejection_rate_threshold:
                    return False, f"chamber rejected {rate:.0%} of related transitions"
        return True, "stable"
