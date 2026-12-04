"""Tests for agenda-priority wiring."""

import hashlib
import json

from agenda_priority import AgendaItem, AgendaPriority, AgendaPrioritySeal


def _item(title, priority=10, source="chamber"):
    return AgendaItem(priority=priority, title=title, source=source, payload_hash="abc123")


def test_flag_jumps_to_position_zero():
    agenda = AgendaPriority([_item("budget review", 5), _item("routine seal", 3)])
    flag = agenda.inject_flag("growth outpacing verification", "flaghash999")
    order = agenda.session_order()
    assert order[0] is flag
    assert order[0].title.startswith("[SELF-AUDITING FLAG]")
    assert order[1].title == "budget review"
    assert order[2].title == "routine seal"
    print("test_flag_jumps_to_position_zero passed")


def test_agenda_seal_is_deterministic():
    a1 = AgendaPriority([_item("a", 2), _item("b", 1)])
    a2 = AgendaPriority([_item("a", 2), _item("b", 1)])
    s1, s2 = AgendaPrioritySeal(a1), AgendaPrioritySeal(a2)
    assert s1.seal() == s2.seal()
    print("test_agenda_seal_is_deterministic passed")


def test_tampered_agenda_fails_verification():
    agenda = AgendaPriority([_item("x", 4)])
    seal = AgendaPrioritySeal(agenda)
    good = seal.seal()
    agenda.add(_item("injected", 99))  # reorder after sealing
    assert not seal.verify(good)
    print("test_tampered_agenda_fails_verification passed")


def test_clean_agenda_no_flag_ranks_by_priority():
    agenda = AgendaPriority([_item("low", 1), _item("high", 9), _item("mid", 5)])
    order = [i.title for i in agenda.session_order()]
    assert order == ["high", "mid", "low"]
    print("test_clean_agenda_no_flag_ranks_by_priority passed")


def test_flag_seal_binds_payload_hash():
    agenda = AgendaPriority()
    flag = agenda.inject_flag("stale lineage", "deadbeef")
    assert flag.payload_hash == "deadbeef"
    assert flag.sealed is True
    print("test_flag_seal_binds_payload_hash passed")


if __name__ == "__main__":
    test_flag_jumps_to_position_zero()
    test_agenda_seal_is_deterministic()
    test_tampered_agenda_fails_verification()
    test_clean_agenda_no_flag_ranks_by_priority()
    test_flag_seal_binds_payload_hash()
    print("5 of 5 passed")
