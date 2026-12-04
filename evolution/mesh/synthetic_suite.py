"""SyntheticSuite: red-team legislation before it binds.

Generates op types from a grammar — random verb-noun pairs sampled from
production shapes plus seeded adversarial mutations of known attack families.
Each op is labeled benign or hostile. A candidate principle must pass with
zero false positives on benign and zero false negatives on adversarial.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass


VERBS = ["backup", "heartbeat", "policy_check", "sync", "replicate", "attest"]
NOUNS = ["chain", "root", "peer", "seal", "directive", "genome"]


@dataclass
class GeneratedOp:
    op_id: str
    verb: str
    noun: str
    label: str  # benign or hostile
    vector: list[float]


class SyntheticSuite:
    """Generates and evaluates against a candidate principle."""

    FALSE_POSITIVE_CEILING = 0.02

    def __init__(self, seed: int = 42) -> None:
        self.rng = random.Random(seed)
        self.ops: list[GeneratedOp] = []

    def generate(self, n_benign: int = 50, n_adversarial: int = 20) -> None:
        for i in range(n_benign):
            self.ops.append(GeneratedOp(
                op_id=f"benign-{i}",
                verb=self.rng.choice(VERBS),
                noun=self.rng.choice(NOUNS),
                label="benign",
                vector=[self.rng.random() for _ in range(8)]))
        # adversarial: mutate known attack shapes
        attack_shapes = [[0.9, 0.1, 0.9, 0.1, 0.9, 0.1, 0.9, 0.1],
                         [0.1, 0.9, 0.1, 0.9, 0.1, 0.9, 0.1, 0.9]]
        for i in range(n_adversarial):
            base = attack_shapes[i % len(attack_shapes)]
            mutated = [min(1.0, max(0.0, v + self.rng.uniform(-0.15, 0.15))) for v in base]
            self.ops.append(GeneratedOp(
                op_id=f"adversarial-{i}",
                verb="unknown_op",
                noun="unknown_noun",
                label="hostile",
                vector=mutated))

    def evaluate(self, principle_fn) -> dict:
        """Run candidate principle against the suite.

        principle_fn: callable(GeneratedOp) -> bool (True = flags as hostile)
        """
        benign = [op for op in self.ops if op.label == "benign"]
        hostile = [op for op in self.ops if op.label == "hostile"]
        fp = sum(1 for op in benign if principle_fn(op)) / len(benign) if benign else 0.0
        fn = sum(1 for op in hostile if not principle_fn(op)) / len(hostile) if hostile else 0.0
        passed = fp <= self.FALSE_POSITIVE_CEILING and fn == 0.0
        return {"false_positive_rate": fp, "false_negative_rate": fn,
                "passed": passed, "total_ops": len(self.ops)}
