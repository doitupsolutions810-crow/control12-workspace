"""Tests for attested-checkpoint staging recovery rehearsal."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from attestation_verifier import verify_attestation
from checkpoint_import import CheckpointImportError, run_sandbox_recovery_drill
from continuity import MeshContinuity
from export_script import ExportScript

REPOSITORY = "doitupsolutions810-crow/control12-workspace"
SOURCE_REF = "refs/heads/main"
SIGNER_WORKFLOW = f"{REPOSITORY}/.github/workflows/evolution-mesh-release.yml"
GOVERNANCE_KEY = "staging-test-key"


def make_checkpoint():
    files = {
        "preamble.py": b"POLICY = 'preserve-reversibility'\n",
        "service.py": b"status = 'healthy'\n",
        "routing.py": b"route = 'stable'\n",
    }
    root = tempfile.mkdtemp()
    try:
        for path, content in files.items():
            with open(os.path.join(root, path), "wb") as handle:
                handle.write(content)
        export_data = ExportScript(
            root, GOVERNANCE_KEY, "preamble-test"
        ).export(commit="f" * 40)
    finally:
        shutil.rmtree(root)

    payload = (json.dumps(export_data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(suffix=".json") as artifact:
        artifact.write(payload)
        artifact.flush()
        receipt = verify_attestation(
            artifact.name,
            repository=REPOSITORY,
            source_commit=export_data["commit"],
            source_ref=SOURCE_REF,
            signer_workflow=SIGNER_WORKFLOW,
            runner=lambda command, **kwargs: SimpleNamespace(stdout=json.dumps([{
                "verificationResult": {
                    "signature": {"certificate": {"subject": "github-actions"}},
                    "statement": {
                        "predicateType": "https://slsa.dev/provenance/v1",
                        "subject": [{
                            "name": "mesh-export.json",
                            "digest": {"sha256": hashlib.sha256(Path(command[3]).read_bytes()).hexdigest()},
                        }],
                    },
                }
            }])),
        )
    engine = MeshContinuity(GOVERNANCE_KEY)
    checkpoint = engine.register_checkpoint(
        "trusted-release",
        export_data,
        files,
        attestation=receipt,
        repository=REPOSITORY,
        source_ref=SOURCE_REF,
        signer_workflow=SIGNER_WORKFLOW,
        checkpoint_id="staging-release",
    )
    return engine, checkpoint


def test_staging_node_diverges_then_recovers_and_converges():
    engine, checkpoint = make_checkpoint()
    drill = run_sandbox_recovery_drill(
        engine, checkpoint, governance_key=GOVERNANCE_KEY
    )
    assert drill["before"] == "divergent"
    assert drill["recovery"] == "recovered"
    assert drill["after"] == "in-sync"
    assert drill["files_changed"] == [drill["corrupted_path"]]
    assert drill["sandbox_only"] is True
    assert drill["plan_consumed"] is True
    assert drill["merkle_root"] == checkpoint.merkle_root


def test_staging_drill_requires_non_preamble_source():
    engine = MeshContinuity(GOVERNANCE_KEY)
    try:
        run_sandbox_recovery_drill(
            engine,
            type("Checkpoint", (), {
                "files": {"preamble.py": b"POLICY = True\n"},
                "commit": "a" * 40,
                "checkpoint_id": "only-preamble",
            })(),
            governance_key=GOVERNANCE_KEY,
        )
        raise AssertionError("a meaningful corruption target must be required")
    except CheckpointImportError as exc:
        assert "non-preamble" in str(exc)


if __name__ == "__main__":
    tests = [
        test_staging_node_diverges_then_recovers_and_converges,
        test_staging_drill_requires_non_preamble_source,
    ]
    for test in tests:
        test()
        print(f"{test.__name__} passed")
    print(f"ALL {len(tests)} STAGING IMPORT TESTS PASSED")
