# Generation 22 — Outcome reporter: real shipped results replace synthetic Brier scores

Generation 22 closes the gap between the staging exercise (synthetic scores) and
production behavior. The Outcome Reporter hashes what actually happened after a
lease into a chained Brier ledger that the calibrated portfolio consumes as
evidence.

## What changed

- `outcome_reporter.py`: frozen dataclasses for OutcomeReport, BrierLedgerEntry,
  and OutcomeReporterResult. OutcomeReporter chains entries by hashing each
  report with its prior entry hash — tampering any link breaks the seal.
  Polarity is derived from kind (test pass, attestation seal, refutation
  survived are positive; test fail, refutation collapsed, checkpoint rejected
  are negative).
- `outcome_reporter_test.py`: ten assertions covering polarity mapping, chain
  linkage, deterministic ledger hashes, verifier rejection of tampered entry
  hashes and broken chains, polarity counts, script-free markdown rendering,
  and empty-ledger stability.
- Hook points: the checkpoint and ratification-seal steps in
  evolution-mesh-release.yml can now emit OutcomeReport payloads that this
  module seals. The actuator re-ranks on ledger evidence instead of exercise
  placeholders.

## Design note

The reporter does not score confidence itself — it records the actor's stated
confidence alongside the outcome. The Brier score is computed downstream by
comparing stated confidence against realized polarity, which keeps the ledger
honest: a program that claims 0.9 confidence and fails is a different ledger
entry than one that claimed 0.3 and failed.
