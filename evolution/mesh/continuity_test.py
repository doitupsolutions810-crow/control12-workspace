"""Tests for generation-2 mesh checkpoint continuity and sandbox recovery."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from attestation_verifier import verify_attestation
from continuity import ContinuityError, MeshContinuity
from export_script import ExportScript

REPOSITORY = "doitupsolutions810-crow/control12-workspace"
SOURCE_REF = "refs/heads/main"
SIGNER_WORKFLOW = f"{REPOSITORY}/.github/workflows/evolution-mesh-release.yml"
GOVERNANCE_KEY = "continuity-test-key"


def fake_gh_runner(command, **kwargs):
    assert command[:3] == ["gh", "attestation", "verify"]
    assert "--repo" in command and command[command.index("--repo") + 1] == REPOSITORY
    assert "--signer-workflow" in command
    assert command[command.index("--signer-workflow") + 1] == SIGNER_WORKFLOW
    assert command[command.index("--source-ref") + 1] == SOURCE_REF
    assert "--format" in command and command[command.index("--format") + 1] == "json"
    digest = hashlib.sha256(Path(command[3]).read_bytes()).hexdigest()
    result = [{
        "verificationResult": {
            "signature": {"certificate": {"subject": "github-actions"}},
            "statement": {
                "predicateType": "https://slsa.dev/provenance/v1",
                "subject": [{"name": "mesh-export.json", "digest": {"sha256": digest}}],
            },
        }
    }]
    return SimpleNamespace(stdout=json.dumps(result))


def make_export(files, commit, governance_key=GOVERNANCE_KEY):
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


def make_receipt(export_data, runner=fake_gh_runner):
    artifact_bytes = (
        json.dumps(export_data, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    with tempfile.NamedTemporaryFile(suffix=".json") as artifact:
        artifact.write(artifact_bytes)
        artifact.flush()
        return verify_attestation(
            artifact.name,
            repository=REPOSITORY,
            source_commit=export_data["commit"],
            source_ref=SOURCE_REF,
            signer_workflow=SIGNER_WORKFLOW,
            runner=runner,
        )


def register(engine, node_id, export_data, files, checkpoint_id=None, receipt=None):
    return engine.register_checkpoint(
        node_id,
        export_data,
        files,
        attestation=receipt or make_receipt(export_data),
        repository=REPOSITORY,
        source_ref=SOURCE_REF,
        signer_workflow=SIGNER_WORKFLOW,
        checkpoint_id=checkpoint_id,
    )


def test_matching_verified_attestation_is_required():
    engine = MeshContinuity(GOVERNANCE_KEY)
    trusted_files = {"config.py": b"mode = 'safe'\n"}
    trusted_export = make_export(trusted_files, "a" * 40)
    receipt = make_receipt(trusted_export)

    forged_files = {"config.py": b"mode = 'forged'\n"}
    forged_export = make_export(forged_files, "b" * 40)
    try:
        register(engine, "node-a", forged_export, forged_files, receipt=receipt)
        raise AssertionError("a receipt for different artifact bytes must not be accepted")
    except ContinuityError as exc:
        assert "matching GitHub/Sigstore" in str(exc)


def test_divergence_recovery_and_convergence():
    engine = MeshContinuity(GOVERNANCE_KEY)
    trusted_files = {
        "config.py": b"mode = 'safe'\n",
        "routing.py": b"route = 'stable'\n",
    }
    divergent_files = {
        "config.py": b"mode = 'unsafe'\n",
        "routing.py": b"route = 'stable'\n",
    }
    trusted_export = make_export(trusted_files, "c" * 40)
    divergent_export = make_export(divergent_files, "d" * 40)
    trusted = register(
        engine, "anchor-node", trusted_export, trusted_files, "trusted-release"
    )
    state = {"files": divergent_files.copy(), "export_data": divergent_export}

    before = engine.assess_node(
        "test-node", state["export_data"], state["files"], "trusted-release"
    )
    assert before["status"] == "divergent"
    assert before["repair_allowed"] is True

    plan = engine.plan_recovery("test-node", "trusted-release", state["files"])
    assert state["files"] == divergent_files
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
    engine = MeshContinuity(GOVERNANCE_KEY)
    trusted_files = {"service.py": b"healthy = True\n"}
    export = make_export(trusted_files, "e" * 40)
    register(engine, "anchor", export, trusted_files, "anchor")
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
    engine = MeshContinuity(GOVERNANCE_KEY)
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
    earlier = make_export(earlier_files, "1" * 40)
    later = make_export(later_files, "2" * 40)
    register(engine, "release-1", earlier, earlier_files, "release-1")
    register(engine, "release-2", later, later_files, "release-2")
    delta = engine.compare_lineage("release-1", "release-2")
    assert delta["added"] == ["add.py"]
    assert delta["removed"] == ["remove.py"]
    assert delta["modified"] == ["change.py"]
    assert delta["root_changed"] is True


def test_unsafe_paths_and_invalid_local_content_fail_closed():
    engine = MeshContinuity(GOVERNANCE_KEY)
    files = {"safe.py": b"value = 1\n"}
    export = make_export(files, "3" * 40)
    register(engine, "anchor", export, files, "anchor")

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
        test_matching_verified_attestation_is_required,
        test_divergence_recovery_and_convergence,
        test_stale_recovery_plan_is_rejected_without_mutation,
        test_lineage_reports_added_removed_and_modified_paths,
        test_unsafe_paths_and_invalid_local_content_fail_closed,
    ]
    for test in tests:
        test()
        print(f"{test.__name__} passed")
    print(f"ALL {len(tests)} CONTINUITY TESTS PASSED")
