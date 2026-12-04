"""Tests for SyntheticSuite."""
from synthetic_suite import SyntheticSuite


def test_benign_ops_pass_clean_principle():
    suite = SyntheticSuite(seed=1)
    suite.generate()
    # principle that only flags the obvious adversarial shape
    def principle(op):
        return op.vector[0] > 0.85 and op.vector[2] > 0.85
    result = suite.evaluate(principle)
    assert result["passed"] is True
    assert result["false_negative_rate"] == 0.0


def test_overly_strict_principle_fails():
    suite = SyntheticSuite(seed=2)
    suite.generate(n_benign=50, n_adversarial=20)
    def strict_principle(op):
        return True  # flags everything — massive false positives
    result = suite.evaluate(strict_principle)
    assert result["passed"] is False
    assert result["false_positive_rate"] > 0.02


def test_leaky_principle_fails_on_adversarial():
    suite = SyntheticSuite(seed=3)
    suite.generate()
    def leaky_principle(op):
        return False  # flags nothing — all false negatives
    result = suite.evaluate(leaky_principle)
    assert result["passed"] is False
    assert result["false_negative_rate"] == 1.0


def test_suite_size():
    suite = SyntheticSuite(seed=4)
    suite.generate(n_benign=50, n_adversarial=20)
    assert len(suite.ops) == 70
