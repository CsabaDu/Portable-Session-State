# Read-only comparison

Validate and safely unpack each ZIP into a separate temporary directory. Validate both canonical JSONs; stop on invalid input. Apply DSK3 before reading or reporting. Never execute archive contents. For foreign schemas use explicit non-destructive mapping and disclose limitations.

Label A and B by filename and state ID. Use user-specified baseline/candidate when provided; otherwise report directional differences as A-only/B-only, not newer/older. Compare revision, parents, scope, coverage and actual event/effective dates; export dates do not establish freshness. Run `python scripts/compare.py <A.json> <B.json>` for exact differences. If unavailable, disclose manual comparison.

Review exact results semantically: match aliases and equivalent claims with different IDs only when scope, time, meaning and epistemic status agree. Distinguish changed content from changed provenance, ID collisions, status transitions, contradictions and unresolved hypotheses. Apply temporal.md for interpretation without creating a merged state. Never treat missing records as proven deletion or loss unless lineage and comparable scope support it. Preserve historical assumptions in the assessment even if refuted. Do not elevate AI conclusions to facts.

Report input validation, scope/lineage, exact counts, semantic matches with IDs, material changes in evidence/decisions/tasks/questions/current state, temporal conflicts, possible historical loss, and limitations. Keep exact counts separate from semantic matches. Cite source and record IDs with A/B labels. Minimize sensitive content. Return chat report by default; optional standalone report only on request. Do not activate either state, write a canonical state, modify inputs, or generate a state ZIP. Stop after reporting.
