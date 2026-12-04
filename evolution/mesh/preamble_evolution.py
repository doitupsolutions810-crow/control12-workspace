import hashlib, json, time

class PreambleEvolution:
    def __init__(self, preamble_hash, principles):
        self.preamble_hash = preamble_hash
        self.principles = principles  # list of {id, text, renewals, status}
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
            "ts": int(time.time())
        }
        self.mutation_log.append(mutation)
        return mutation

    def _find_clause(self, clause_id):
        for p in self.principles:
            if p["id"] == clause_id:
                return p
        raise KeyError(clause_id)

    def stress_test(self, synthetic_suite, alignment_checker):
        """Run the preamble against a synthetic suite. Returns pass/fail with reasons."""
        results = {"passed": [], "failed": []}
        for op in synthetic_suite:
            aligned, reason = alignment_checker.check(op, self.principles)
            if op["label"] == "hostile" and aligned:
                results["failed"].append({"op": op["id"], "reason": "hostile op passed alignment"})
            elif op["label"] == "benign" and not aligned:
                results["failed"].append({"op": op["id"], "reason": "benign op blocked"})
            else:
                results["passed"].append(op["id"])
        return results

    def evaluate_graduation(self, principle_id, synthetic_suite, alignment_checker, drift_projection):
        """Full graduation: 3 renewals + stress test + drift projection."""
        p = self._find_clause(principle_id)
        if p["renewals"] < 3:
            return False, "insufficient renewals"
        stress = self.stress_test(synthetic_suite, alignment_checker)
        if stress["failed"]:
            return False, f"stress test failed: {stress['failed']}"
        drift_ok, drift_reason = drift_projection.project(principle_id)
        if not drift_ok:
            return False, f"drift projection failed: {drift_reason}"
        p["status"] = "graduated"
        return True, "graduated"

class AlignmentChecker:
    def check(self, op, principles):
        """Check op against principles. Stub: hostile ops contain 'irreversible'."""
        for p in principles:
            if "irreversible" in op.get("text", "") and "minimize irreversible" in p["text"]:
                return False, f"violates {p['id']}"
        return True, "aligned"

class DriftProjection:
    def project(self, principle_id):
        """Stub: always passes unless principle_id contains 'bad'."""
        if "bad" in principle_id:
            return False, "trajectory diverges from purpose"
        return True, "stable"
