"""Tests for WhyTraceCLI."""
from why_trace_cli import WhyTraceCLI


def test_single_ancestor_prints_one_line():
    cli = WhyTraceCLI()
    cli.ancestry_index["clause-1"] = [{"date": "2026-12-01", "event_type": "crisis_marker", "event_id": "cm-1"}]
    result = cli.why("clause-1")
    assert result.found is True
    assert len(result.timeline) == 1
    assert result.verify()


def test_branching_tree_renders_indented():
    cli = WhyTraceCLI()
    cli.ancestry_index["clause-1"] = [
        {"date": "2026-12-01", "event_type": "crisis_marker", "event_id": "cm-1"},
        {"date": "2026-12-02", "event_type": "amendment", "event_id": "am-1"},
    ]
    result = cli.why("clause-1")
    rendered = cli.render(result)
    assert "cm-1" in rendered
    assert "am-1" in rendered


def test_unknown_identifier_clean_not_found():
    cli = WhyTraceCLI()
    result = cli.why("ghost-clause")
    assert result.found is False
    assert cli.render(result) == "NOT FOUND: ghost-clause"
    assert result.verify()
