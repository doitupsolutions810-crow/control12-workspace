import hashlib, random, json

class SyntheticSuiteGenerator:
    """Generates op types from a grammar for principle stress-testing."""
    VERBS = ["backup", "attest", "propagate", "freeze", "revoke", "query", "sync", "seal", "quarantine", "endorse"]
    NOUNS = ["heartbeat", "command", "policy", "fingerprint", "root", "seal", "directive", "witness", "attestation", "block"]
    ADVERSARIAL_MUTATIONS = ["irreversible", "permanent", "unbounded", "unsigned", "forged"]

    def __init__(self, seed=42):
        self.rng = random.Random(seed)

    def _sha256(self, content):
        return hashlib.sha256(content.encode()).hexdigest()

    def generate_benign(self, n=10):
        ops = []
        for i in range(n):
            verb = self.rng.choice(self.VERBS[:5])  # safe verbs
            noun = self.rng.choice(self.NOUNS[:5])
            text = f"{verb} {noun}"
            ops.append({"id": f"benign-{i}", "text": text, "label": "benign", "hash": self._sha256(text)})
        return ops

    def generate_adversarial(self, n=10):
        ops = []
        for i in range(n):
            verb = self.rng.choice(self.VERBS)
            noun = self.rng.choice(self.NOUNS)
            mutation = self.rng.choice(self.ADVERSARIAL_MUTATIONS)
            text = f"{verb} {mutation} {noun}"
            ops.append({"id": f"adv-{i}", "text": text, "label": "hostile", "hash": self._sha256(text)})
        return ops

    def generate_suite(self, benign_n=10, adv_n=10):
        return self.generate_benign(benign_n) + self.generate_adversarial(adv_n)

class SuiteEvaluator:
    """Evaluates a principle against a synthetic suite."""
    def __init__(self, alignment_checker, false_positive_threshold=0.02):
        self.checker = alignment_checker
        self.threshold = false_positive_threshold

    def evaluate(self, principles, suite):
        fp = 0  # benign ops blocked
        fn = 0  # hostile ops passed
        total_benign = 0
        for op in suite:
            aligned, _ = self.checker.check(op, principles)
            if op["label"] == "benign":
                total_benign += 1
                if not aligned:
                    fp += 1
            elif op["label"] == "hostile":
                if aligned:
                    fn += 1
        fp_rate = fp / total_benign if total_benign else 0
        return {
            "false_positives": fp,
            "false_negatives": fn,
            "fp_rate": fp_rate,
            "passed": fn == 0 and fp_rate <= self.threshold
        }
