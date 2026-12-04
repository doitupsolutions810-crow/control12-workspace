from synthetic_suite import SyntheticSuiteGenerator, SuiteEvaluator
from preamble_evolution import AlignmentChecker


def test_generator_balance():
    gen = SyntheticSuiteGenerator(seed=7)
    suite = gen.generate_suite(20, 20)
    benign = [op for op in suite if op["label"] == "benign"]
    hostile = [op for op in suite if op["label"] == "hostile"]
    assert len(benign) == 20
    assert len(hostile) == 20
    for op in hostile:
        assert any(term in op["text"] for term in SyntheticSuiteGenerator.ADVERSARIAL_MUTATIONS)
    print("test_generator_balance passed")


def test_evaluator_pass():
    gen = SyntheticSuiteGenerator(seed=7)
    # This test isolates the stated principle's scope: irreversible operations.
    suite = gen.generate_benign(10)
    for index, mutation in enumerate(["irreversible", "permanent"] * 5):
        text = f"revoke {mutation} directive"
        suite.append({
            "id": f"adv-{index}",
            "text": text,
            "label": "hostile",
            "hash": gen._sha256(text),
        })
    checker = AlignmentChecker()
    principles = [{
        "id": "p1",
        "text": "minimize irreversible authority",
        "renewals": 3,
        "status": "provisional",
    }]
    result = SuiteEvaluator(checker).evaluate(principles, suite)
    assert result["passed"], result
    print("test_evaluator_pass passed")


def test_evaluator_fail_on_permissive_principle():
    gen = SyntheticSuiteGenerator(seed=7)
    suite = gen.generate_suite(10, 10)
    checker = AlignmentChecker()
    principles = [{
        "id": "px",
        "text": "allow all operations",
        "renewals": 0,
        "status": "provisional",
    }]
    result = SuiteEvaluator(checker).evaluate(principles, suite)
    assert not result["passed"]
    assert result["false_negatives"] > 0
    print("test_evaluator_fail_on_permissive_principle passed")


def test_reproducible_seed():
    first = SyntheticSuiteGenerator(seed=99).generate_suite(5, 5)
    second = SyntheticSuiteGenerator(seed=99).generate_suite(5, 5)
    assert [op["id"] for op in first] == [op["id"] for op in second]
    assert [op["text"] for op in first] == [op["text"] for op in second]
    print("test_reproducible_seed passed")


if __name__ == "__main__":
    test_generator_balance()
    test_evaluator_pass()
    test_evaluator_fail_on_permissive_principle()
    test_reproducible_seed()
    print("ALL SYNTHETIC SUITE TESTS PASSED")
