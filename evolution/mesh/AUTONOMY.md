# Evolution Mesh Generation 4: bounded autonomy

## Enabled behavior

The Evolution Mesh release workflow runs automatically on every push to `main`, on a daily UTC schedule, and when manually dispatched. After the checkpoint job publishes the commit-tagged export, a second GitHub-hosted Actions job runs on a separate ephemeral runner.

The independent worker:
1. Checks out the exact source commit.
2. Downloads the published checkpoint manifest from that commit's release.
3. Verifies GitHub/Sigstore provenance against the repository, `refs/heads/main`, the designated release workflow, source commit, GitHub Actions OIDC issuer, and artifact digest.
4. Imports the checkpoint into a fresh in-memory continuity engine.
5. Creates controlled divergence in a disposable staging fixture, detects it, applies a one-use recovery plan, and verifies Merkle convergence.
6. Records the outcome in the GitHub Actions job summary.

## Autonomy boundary

This is autonomous CI/staging operation, not authority to administer production infrastructure.

Allowed without per-run human approval:
- Read the repository and its published checkpoint artifacts.
- Verify signed provenance.
- Create and repair disposable in-memory staging fixtures.
- Run tests and publish CI logs/job summaries.
- Publish the existing commit-tagged checkpoint assets from the release workflow.

Not authorized:
- SSH, remote shell, or direct production-node access.
- Writes to production filesystems, databases, clusters, or network topology.
- Creating, rotating, or exposing credentials or secrets.
- Changing branch protection, repository permissions, or GitHub secrets.
- Merging pull requests or deploying application services autonomously.
- Treating a digest-only bootstrap token as an authentication credential.

## Fail-closed conditions

The worker exits unsuccessfully if the release asset is missing, the source checkout does not match the checkpoint commit, attestation verification fails, the manifest is invalid, or recovery does not converge exactly. No production repair fallback exists.

## Operator controls

- Disable the workflow in GitHub Actions to stop scheduled and push-triggered worker execution.
- Remove the schedule trigger to stop daily runs while retaining push validation.
- Re-enable execution only after reviewing failed run logs and restoring the expected workflow.
- Any future production-node integration requires a separately reviewed design, explicit scoped credentials, a human approval gate, and an independently tested rollback procedure.

## Current deployment status

Generation 4 enables separate-runner autonomous checkpoint verification and sandbox recovery rehearsal. It does not provision a persistent worker host or connect to live mesh nodes. GitHub-hosted runners are ephemeral machines created for each workflow job.
