"""Tests for ClauseAncestryQuery."""
from clause_ancestry_query import ClauseAncestryQuery, ProvenanceLink


def test_clause_traces_to_originating_crisis():
    q = ClauseAncestryQuery()
    link = ProvenanceLink("clause-1", "crisis-1", "crisis_marker", "seal-abc")
    q.add_link(link)
    result = q.trace("clause-1")
    assert len(result) == 1
    assert result[0].source_event_id == "crisis-1"


def test_uncited_clause_returns_empty():
    q = ClauseAncestryQuery()
    assert q.trace("unknown-clause") == []


def test_query_seal_deterministic():
    q1 = ClauseAncestryQuery()
    q2 = ClauseAncestryQuery()
    l = ProvenanceLink("clause-1", "crisis-1", "crisis_marker", "seal-abc")
    q1.add_link(l)
    q2.add_link(ProvenanceLink("clause-1", "crisis-1", "crisis_marker", "seal-abc"))
    assert q1.query_seal("clause-1") == q2.query_seal("clause-1")


def test_branching_tree_structure():
    q = ClauseAncestryQuery()
    q.add_link(ProvenanceLink("clause-1", "crisis-1", "crisis_marker", "seal-a", parent_clause=None))
    q.add_link(ProvenanceLink("clause-2", "amend-1", "threshold_amendment", "seal-b", parent_clause="clause-1"))
    tree = q.trace_tree("clause-1")
    assert tree["clause_id"] == "clause-1"
    assert len(tree["provenance"]) == 1
