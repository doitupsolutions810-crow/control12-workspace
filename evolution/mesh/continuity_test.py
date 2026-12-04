"""Tests for generation-2 mesh checkpoint continuity and sandbox recovery."""
import os
import shutil
import tempfile

from continuity import ContinuityError, MeshContinuity
from export_script import ExportScript


def make_export(files, commit, governance_key="continuity-test-key"):
    root = tempfile.mkdtemp()
    try:
        for path, content in files.items():
            full_path = os.path.join(root, *path.split("/"))
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "wb") as handle:
                handle.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return ExportScript(root, governance_key, "preamble-test").export(commit=commit)
    finally:
        shutil.rmtree(root)


def test_provenance_is_required_for_trusted_registration():
    engine = MeshContinuity("continuity-test-key")
    files = {"config.py": b"mode = 'safe'\n"}
    export = make_export(files, "a" * 40)
    try:
        engine.register_checkpoint("node-a", export, files, provenance_verified=False)
        raise AssertionError("unattested checkpoint must not become trusted")
    except ContinuityError as exc:
        assert "provenance" in str(exc)


def test_divergence_recovery_and_convergence():
    engine = MeshContinuity("continuity-test-key")
    trusted_files = {
        "config.py": b"mode = 'safe'\n",
        "routing.py": b"route = 'stable'\n",
    }
    divergent_files = {
        "config.py": b"mode = 'unsafe'\n",
        "routing.py": b"route = 'stable'\n",
    }
    trusted_export = make_export(trusted_files, "b" * 40)
    divergent_export = make_export(divergent_files, "c" * 40)
    trusted = engine.register_checkpoint(
        "anchor-node", trusted_export, trusted_files,
        provenance_verified=True, checkpoint_id="trusted-release"
    )
    state = {"files": divergent_files.copy(), "export_data": divergent_export}

    before = engine.assess_node(
        "test-node", state["export_data"], state["files"], "trusted-release"
    )
    assert before["status"] == "divergent"
    assert before["repair_allowed"] is True

    plan = engine.plan_recovery("test-node", "trusted-release", state["files"])
    assert state["files"] == divergent_files  # planning must be side-effect free
    assert plan["mode"] == "sandbox-only"

    try:
        engine.apply_sandbox_recovery(plan, {"test-node": state}, sandbox=False)
        raise AssertionError("recovery must refuse without explicit sandbox mode")
    except ContinuityError as exc:
        assert "sandbox=True" in str(exc)

    outcome = engine.apply_sandbox_recovery(plan, {"test-node": state}, sandbox=True)
    assert outcome["status"] == "recovered"
    assert outcome["sandbox_only"] is True
    assert outcome["files_changed"] == ["config.py"]
    assert state["files"] == trusted_files

    after = engine.assess_node(
        "test-node", state["export_data"], state["files"], trusted.checkpoint_id
    )
    assert after["status"] == "in-sync"
    assert after["observed_root"] == trusted.merkle_root

    try:
        engine.apply_sandbox_recovery(plan, {"test-node": state}, sandbox=True)
        raise AssertionError("a recovery plan must be one-use")
    except ContinuityError as exc:
        assert "already been used" in str(exc)


def test_stale_recovery_plan_is_rejected_without_mutation():
    engine = MeshContinuity("continuity-test-key")
    trusted_files = {"service.py": b"healthy = True\n"}
    export = make_export(trusted_files, "d" * 40)
    engine.register_checkpoint(
        "anchor", export, trusted_files, provenance_verified=True, checkpoint_id="anchor"
    )
    node = {"files": {"service.py": b"healthy = False\n"}, "export_data": None}
    plan = engine.plan_recovery("node-x", "anchor", node["files"])
    node["files"]["service.py"] = b"changed-after-plan\n"
    before = node["files"].copy()
    try:
        engine.apply_sandbox_recovery(plan, {"node-x": node}, sandbox=True)
        raise AssertionError("stale target state must reject recovery")
    except ContinuityError as exc:
        assert "changed after planning" in str(exc)
    assert node["files"] == before


def test_lineage_reports_added_removed_and_modified_paths():
    engine = MeshContinuity("continuity-test-key")
    earlier_files = {
        "keep.py": b"value = 1\n",
        "remove.py": b"obsolete = True\n",
        "change.py": b"version = 1\n",
    }
    later_files = {
        "keep.py": b"value = 1\n",
        "add.py": b"new_component = True\n",
        "change.py": b"version = 2\n",
    }
    earlier = make_export(earlier_files, "e" * 40)
    later = make_export(later_files, "f" * 40)
    engine.register_checkpoint(
        "release-1", earlier, earlier_files, provenance_verified=True,
        checkpoint_id="release-1"
    )
    engine.register_checkpoint(
        "release-2", later, later_files, provenance_verified=True,
        checkpoint_id="release-2"
    )
    delta = engine.compare_lineage("release-1", "release-2")
    assert delta["added"] == ["add.py"]
    assert delta["removed"] == ["remove.py"]
    assert delta["modified"] == ["change.py"]
    assert delta["root_changed"] is True


def test_unsafe_paths_and_invalid_local_content_fail_closed():
    engine = MeshContinuity("continuity-test-key")
    files = {"safe.py": b"value = 1\n"}
    export = make_export(files, "1" * 40)
    engine.register_checkpoint(
        "anchor", export, files, provenance_verified=True, checkpoint_id="anchor"
    )

    bad_export = dict(export)
    bad_export["manifest"] = [dict(export["manifest"][0], path="../escape.py")]
    assessment = engine.assess_node("node", bad_export, {"../escape.py": files["safe.py"]}, "anchor")
    assert assessment["status"] == "invalid-local-checkpoint"
    assert assessment["repair_allowed"] is True

    unknown = engine.assess_node("node", export, files, "missing-anchor")
    assert unknown["status"] == "unknown-anchor"
    assert unknown["repair_allowed"] is False


if __name__ == "__main__":
    tests = [
        test_provenance_is_required_for_trusted_registration,
        test_divergence_recovery_and_convergence,
        test_stale_recovery_plan_is_rejected_without_mutation,
        test_lineage_reports_added_removed_and_modified_paths,
        test_unsafe_paths_and_invalid_local_content_fail_closed,
    ]
    for test in tests:
        test()
        print(f"{test.__name__} passed")
    print(f"ALL {len(tests)} CONTINUITY TESTS PASSED")
