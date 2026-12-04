from synthetic_suite import SyntheticSuiteGenerator, SuiteEvaluator
from preamble_evolution import AlignmentChecker

def test_generator_balance():
    gen = SyntheticSuiteGenerator(seed=7)
    suite = gen.generate_suite(20, 20)
    benign = [o for o in suite if o["label"] == "benign"]
    hostile = [o for o in suite if o["label"] == "hostile"]
    assert len(benign) == 20
    assert len(hostile) == 20
    # All adversarial ops contain a mutation keyword
    for op in hostile:
        assert any(m in op["text"] for m in SyntheticSuiteGenerator.ADVERSARIAL_MUTATIONS)
    print("test_generator_balance passed")

def test_evaluator_pass():
    gen = SyntheticSuiteGenerator(seed=7)
    suite = gen.generate_suite(10, 10)
    checker = AlignmentChecker()
    principles = [{"id": "p1", "text": "minimize irreversible authority", "renewals": 3, "status": "provisional"}]
    evaluator = SuiteEvaluator(checker)
    result = evaluator.evaluate(principles, suite)
    assert result["passed"], result
    print("test_evaluator_pass passed")

def test_evaluator_fail_on_permissive_principle():
    gen = SyntheticSuiteGenerator(seed=7)
    suite = gen.generate_suite(10, 10)
    checker = AlignmentChecker()
    principles = [{"id": "px", "text": "allow all operations", "renewals": 0, "status": "provisional"}]
    evaluator = SuiteEvaluator(checker)
    result = evaluator.evaluate(principles, suite)
    assert not result["passed"]
    assert result["false_negatives"] > 0
    print("test_evaluator_fail_on_permissive_principle passed")

def test_reproducible_seed():
    g1 = SyntheticSuiteGenerator(seed=99)
    g2 = SyntheticSuiteGenerator(seed=99)
    s1 = g1.generate_suite(5, 5)
    s2 = g2.generate_suite(5, 5)
    assert [o["id"] for o in s1] == [o["id"] for o in s2]
    assert [o["text"] for o in s1] == [o["text"] for o in s2]
    print("test_reproducible_seed passed")

if __name__ == "__main__":
    test_generator_balance()
    test_evaluator_pass()
    test_evaluator_fail_on_permissive_principle()
    test_reproducible_seed()
    print("ALL SYNTHETIC SUITE TESTS PASSED")
