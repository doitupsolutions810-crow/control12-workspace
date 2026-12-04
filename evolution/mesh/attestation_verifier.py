"""Fail-closed GitHub artifact-attestation verification for Evolution Mesh checkpoints.

The verified receipt is process-local evidence produced only after the GitHub CLI
returns a successful verification for the expected repository, workflow, ref,
and source commit. It is not a bearer credential and must not be serialized.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence


class AttestationVerificationError(ValueError):
    """Raised when checkpoint provenance cannot be independently verified."""


_VERIFICATION_SEAL = object()
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class VerifiedAttestation:
    """Non-serializable-in-spirit process receipt binding bytes to GitHub provenance."""

    artifact_sha256: str
    repository: str
    source_commit: str
    source_ref: str
    signer_workflow: str
    _seal: object = field(repr=False, compare=False)


def is_verified_attestation(
    receipt: object,
    *,
    artifact_sha256: str,
    repository: str,
    source_commit: str,
    source_ref: str,
    signer_workflow: str,
) -> bool:
    """Check the private process seal and every identity/content binding."""
    return (
        isinstance(receipt, VerifiedAttestation)
        and receipt._seal is _VERIFICATION_SEAL
        and receipt.artifact_sha256 == artifact_sha256
        and receipt.repository == repository
        and receipt.source_commit == source_commit
        and receipt.source_ref == source_ref
        and receipt.signer_workflow == signer_workflow
    )


def verify_attestation(
    artifact_path: str | Path,
    *,
    repository: str,
    source_commit: str,
    source_ref: str,
    signer_workflow: str,
    runner: Callable[..., object] = subprocess.run,
) -> VerifiedAttestation:
    """Verify with gh attestation verify and return a receipt bound to artifact bytes.

    Verification uses GitHub's attestation service rather than a supplied offline
    bundle so the current repository identity is checked against GitHub as well.
    """
    artifact = Path(artifact_path)
    if not artifact.is_file():
        raise AttestationVerificationError(f"checkpoint artifact does not exist: {artifact}")
    if not REPOSITORY_RE.fullmatch(repository):
        raise AttestationVerificationError("repository must be owner/name")
    if not COMMIT_RE.fullmatch(source_commit):
        raise AttestationVerificationError("source_commit must be a full 40-character SHA")
    if source_ref != "refs/heads/main":
        raise AttestationVerificationError("trusted mesh checkpoints must originate from refs/heads/main")
    expected_workflow = f"{repository}/.github/workflows/evolution-mesh-release.yml"
    if signer_workflow != expected_workflow:
        raise AttestationVerificationError("signer workflow does not match the mesh release workflow")

    command: Sequence[str] = (
        "gh", "attestation", "verify", str(artifact),
        "--repo", repository,
        "--signer-workflow", signer_workflow,
        "--source-ref", source_ref,
        "--source-digest", source_commit,
        "--predicate-type", "https://slsa.dev/provenance/v1",
        "--cert-oidc-issuer", "https://token.actions.githubusercontent.com",
        "--format", "json",
    )
    try:
        result = runner(
            list(command),
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise AttestationVerificationError("GitHub CLI (gh) is required for provenance verification") from exc
    except subprocess.CalledProcessError as exc:
        detail = (getattr(exc, "stderr", None) or getattr(exc, "stdout", None) or str(exc)).strip()
        raise AttestationVerificationError(f"GitHub attestation verification failed: {detail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AttestationVerificationError("GitHub attestation verification timed out") from exc

    output = getattr(result, "stdout", "")
    try:
        parsed = json.loads(output)
    except (TypeError, json.JSONDecodeError) as exc:
        raise AttestationVerificationError("gh returned no valid JSON verification result") from exc
    if not isinstance(parsed, list) or not parsed:
        raise AttestationVerificationError("gh returned no verified attestations")

    artifact_digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    validated = False
    for item in parsed:
        if not isinstance(item, dict):
            continue
        verification = item.get("verificationResult")
        if not isinstance(verification, dict):
            continue
        signature = verification.get("signature")
        certificate = signature.get("certificate") if isinstance(signature, dict) else None
        statement = verification.get("statement")
        if not isinstance(certificate, dict) or not isinstance(statement, dict):
            continue
        if statement.get("predicateType") != "https://slsa.dev/provenance/v1":
            continue
        subjects = statement.get("subject")
        if not isinstance(subjects, list):
            continue
        if any(
            isinstance(subject, dict)
            and isinstance(subject.get("digest"), dict)
            and subject["digest"].get("sha256") == artifact_digest
            for subject in subjects
        ):
            validated = True
            break
    if not validated:
        raise AttestationVerificationError(
            "gh result did not bind a verified GitHub certificate and SLSA subject digest to this artifact"
        )
    return VerifiedAttestation(
        artifact_sha256=artifact_digest,
        repository=repository,
        source_commit=source_commit,
        source_ref=source_ref,
        signer_workflow=signer_workflow,
        _seal=_VERIFICATION_SEAL,
    )
