# Genome Snapshot publication

The Genome Snapshot workflow publishes a commit-bound release whenever Evolution Mesh source files change on main, and it can also be started manually.

## Release assets

- genome.zip — archive of the complete evolution/mesh source tree, excluding Python bytecode/cache files.
- mesh-export.json — deterministic path-bound Python source manifest, Merkle root, and bootstrap token.
- genome.zip.attestation.json — Sigstore bundle produced by GitHub artifact attestation for genome.zip.

The Merkle manifest covers Python source files. The ZIP archive retains the broader tree, including generation documentation and supporting data. The GitHub artifact attestation authenticates the archive as an output of the repository workflow; the bootstrap token is digest-only unless a governance key secret is configured.

## Verify

Download genome.zip and verify its provenance from the repository root:

    gh attestation verify genome.zip --repo doitupsolutions810-crow/control12-workspace

The checkpoint release workflow remains the canonical checkpoint importer path. The Genome Snapshot release is a convenient full-tree archive and does not itself enroll or bootstrap a live node.
