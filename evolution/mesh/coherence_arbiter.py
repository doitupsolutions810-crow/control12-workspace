class CoherenceArbiter:
    def __init__(self, precedent_store):
        self.precedents = precedent_store
        self.verdicts = []

    def _attestation_depth(self, organ, evidence):
        seals = evidence.get("seals", 0)
        recency = evidence.get("recency_hours", 999)
        independent = evidence.get("independent_verifications", 0)
        depth = seals * 2 + independent
        if recency < 24:
            depth += 3
        elif recency < 72:
            depth += 1
        return depth

    def arbitrate(self, conflict):
        scores = {}
        for organ, evidence in conflict["organs"].items():
            scores[organ] = self._attestation_depth(organ, evidence)
        max_score = max(scores.values())
        winners = [o for o, s in scores.items() if s == max_score]
        if len(winners) == 1:
            verdict = {"conflict_id": conflict["id"], "winner": winners[0], "scores": scores, "type": "binding", "reasoning": f"{winners[0]} held deepest attestation trail"}
        else:
            verdict = {"conflict_id": conflict["id"], "winner": None, "scores": scores, "type": "escalated", "reasoning": "tie — no organ's trail was deepest"}
        self.verdicts.append(verdict)
        self.precedents.store(verdict)
        return verdict

class PrecedentStore:
    def __init__(self):
        self.records = []

    def store(self, verdict):
        self.records.append(verdict)

    def query(self, conflict_pattern):
        return [r for r in self.records if r.get("conflict_id", "").startswith(conflict_pattern)]
