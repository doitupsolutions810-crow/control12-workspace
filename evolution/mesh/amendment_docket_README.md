# Amendment Docket, Subscription Hook, and Deliberation Tempo

Three modules closing the amendment subsystem:

1. **amendment_docket.py** — PublicDocket files proposed amendments, updates status on deliberation transitions, seals a deterministic docket hash, renders zero-script markdown.
2. **amendment_subscription.py** — SubscriptionRegistry hooks meshes to amendment ID streams, pings on status transitions, tracks delivery, seals a registry hash.
3. **deliberation_latency.py** — Fifth-axis heartbeat measuring seconds from proposal to ratification seal, flagging existential drag above seventy-two hours, sealing a tempo axis hash.

All three import from governance_node.py (PreambleAmendment, RatificationReading, AmendmentStatus) verified on main at 0660c513c94e.
