"""Static guard for the Genome Snapshot workflow and exporter CLI contract."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "genome-snapshot.yml"
EXPORTER = ROOT / "evolution" / "mesh" / "export_script.py"
DOC = ROOT / "docs" / "GENOME-SNAPSHOT.md"


def main():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    exporter = EXPORTER.read_text(encoding="utf-8")
    doc = DOC.read_text(encoding="utf-8")

    assert "python -B evolution/mesh/export_script.py" in workflow
    assert "--root evolution/mesh" in workflow
    assert '--output "$RUNNER_TEMP/mesh-export.json"' in workflow
    assert "--preamble-path evolution/mesh/preamble.py" in workflow
    assert 'zip -q -r "$RUNNER_TEMP/genome.zip"' in workflow
    assert "actions/attest@v4" in workflow
    assert "id-token: write" in workflow
    assert "attestations: write" in workflow
    assert "gh release create" in workflow
    assert "gh release upload" in workflow
    assert '"$GITHUB_OUTPUT"' in workflow
    assert '"$GITHUB_ENV"' in workflow
    assert '"$GITHUB_SHA"' in workflow
    assert '"$GITHUB_REPOSITORY"' in workflow
    assert "$GH_ENV" not in workflow
    assert "$GIT_SHA" not in workflow
    assert "${GIT_SHA}" not in workflow
    assert "${GIT_SHA:0:12}" not in workflow
    assert "$GIT_REPOSITORY" not in workflow
    assert "GITH_REPOSITORY" not in workflow
    assert "GITH_SHA" not in workflow
    assert "--root-hash-only" not in workflow
    assert "--sign" not in workflow
    assert 'add_argument("--output", required=True' in exporter
    assert 'add_argument("--root"' in exporter
    assert "gh attestation verify genome.zip" in doc
    print("Genome Snapshot workflow contract tests passed.")


if __name__ == "__main__":
    main()
