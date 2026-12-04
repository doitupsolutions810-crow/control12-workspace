"""Unit tests for independent GitHub artifact-attestation verification."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from attestation_verifier import (
    AttestationVerificationError,
    is_verified_attestation,
    verify_attestation,
)

REPOSITORY = "doitupsolutions810-crow/control12-workspace"
COMMIT = "a" * 40
SOURCE_REF = "refs/heads/main"
WORKFLOW = f"{REPOSITORY}/.github/workflows/evolution-mesh-release.yml"


def test_verification_pins_all_expected_identities_and_bytes():
    with tempfile.TemporaryDirectory() as directory:
        artifact = Path(directory) / "mesh-export.json"
        artifact.write_bytes(b'{"merkle_root":"abc"}\n')
        captured = {}

        def runner(command, **kwargs):
            captured["command"] = command
            captured["kwargs"] = kwargs
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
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

        receipt = verify_attestation(
            artifact,
            repository=REPOSITORY,
            source_commit=COMMIT,
            source_ref=SOURCE_REF,
            signer_workflow=WORKFLOW,
            runner=runner,
        )
        command = captured["command"]
        assert command[command.index("--repo") + 1] == REPOSITORY
        assert command[command.index("--signer-workflow") + 1] == WORKFLOW
        assert command[command.index("--source-ref") + 1] == SOURCE_REF
        assert command[command.index("--source-digest") + 1] == COMMIT
        assert command[command.index("--cert-oidc-issuer") + 1] == "https://token.actions.githubusercontent.com"
        assert captured["kwargs"]["check"] is True
        assert is_verified_attestation(
            receipt,
            artifact_sha256=receipt.artifact_sha256,
            repository=REPOSITORY,
            source_commit=COMMIT,
            source_ref=SOURCE_REF,
            signer_workflow=WORKFLOW,
        )
        artifact.write_bytes(b'{"merkle_root":"tampered"}\n')
        assert not is_verified_attestation(
            receipt,
            artifact_sha256="0" * 64,
            repository=REPOSITORY,
            source_commit=COMMIT,
            source_ref=SOURCE_REF,
            signer_workflow=WORKFLOW,
        )


def test_failed_gh_verification_is_rejected():
    with tempfile.TemporaryDirectory() as directory:
        artifact = Path(directory) / "mesh-export.json"
        artifact.write_text("{}")

        def runner(command, **kwargs):
            raise subprocess.CalledProcessError(1, command, stderr="no matching attestation")

        try:
            verify_attestation(
                artifact, repository=REPOSITORY, source_commit=COMMIT,
                source_ref=SOURCE_REF, signer_workflow=WORKFLOW, runner=runner
            )
            raise AssertionError("failed verification must be rejected")
        except AttestationVerificationError as exc:
            assert "no matching attestation" in str(exc)


def test_empty_or_invalid_verification_json_is_rejected():
    with tempfile.TemporaryDirectory() as directory:
        artifact = Path(directory) / "mesh-export.json"
        artifact.write_text("{}")
        for stdout in ("[]", "not-json", '{"verified":true}'):
            try:
                verify_attestation(
                    artifact, repository=REPOSITORY, source_commit=COMMIT,
                    source_ref=SOURCE_REF, signer_workflow=WORKFLOW,
                    runner=lambda *args, _stdout=stdout, **kwargs: SimpleNamespace(stdout=_stdout),
                )
                raise AssertionError("missing verified attestations must be rejected")
            except AttestationVerificationError:
                pass


def test_workflow_and_ref_are_pinned():
    with tempfile.TemporaryDirectory() as directory:
        artifact = Path(directory) / "mesh-export.json"
        artifact.write_text("{}")
        invalid = [
            {"signer_workflow": f"{REPOSITORY}/.github/workflows/other.yml"},
            {"source_ref": "refs/heads/feature/untrusted"},
            {"repository": "attacker/fork"},
            {"source_commit": "not-a-commit"},
        ]
        for override in invalid:
            values = {
                "repository": REPOSITORY,
                "source_commit": COMMIT,
                "source_ref": SOURCE_REF,
                "signer_workflow": WORKFLOW,
            }
            values.update(override)
            try:
                verify_attestation(
                    artifact,
                    **values,
                    runner=lambda *args, **kwargs: SimpleNamespace(stdout='[{"verificationResult":{"signature":{"certificate":{}},"statement":{"predicateType":"https://slsa.dev/provenance/v1","subject":[{"digest":{"sha256":"%s"}}]}}}]' % ("0" * 64)),
                )
                raise AssertionError("unexpected identity configuration must fail closed")
            except AttestationVerificationError:
                pass


if __name__ == "__main__":
    tests = [
        test_verification_pins_all_expected_identities_and_bytes,
        test_failed_gh_verification_is_rejected,
        test_empty_or_invalid_verification_json_is_rejected,
        test_workflow_and_ref_are_pinned,
    ]
    for test in tests:
        test()
        print(f"{test.__name__} passed")
    print(f"ALL {len(tests)} ATTESTATION VERIFIER TESTS PASSED")
