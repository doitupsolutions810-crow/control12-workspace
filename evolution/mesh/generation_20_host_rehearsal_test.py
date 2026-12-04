"""Static guard for the live rootless OCI host rehearsal."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "rootless-oci-host-rehearsal.yml"
SCRIPT = ROOT / "evolution" / "mesh" / "oci_live_host_rehearsal.py"
DOC = ROOT / "evolution" / "mesh" / "GENERATION-20.md"

def main():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    script = SCRIPT.read_text(encoding="utf-8")
    doc = DOC.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow
    assert "branches: [main]" in workflow
    assert "'evolution/mesh/oci_live_host_rehearsal.py'" in workflow
    assert "runs-on: [self-hosted, linux, control12, rootless-podman]" in workflow
    assert "ref: main" in workflow
    for key in ("C12_WORKER_IMAGE", "C12_SECCOMP_PROFILE", "C12_SECCOMP_SHA256"):
        assert key in workflow and key in script
    assert "python -B evolution/mesh/oci_live_host_rehearsal.py" in workflow
    assert 'workload="sha256"' in script
    assert "ledger.verify_chain()" in script
    assert "does not provision a host" in doc
    assert "does not prove container escape resistance" in doc
    print("Generation 20 live host rehearsal contract tests passed.")

if __name__ == "__main__":
    main()
