# Portable Session State

**Version 1.3.1 | Aggregate · Preserve · Continue**

## 1. Purpose

Portable Session State captures the continuation-relevant knowledge and analytical state of a conversation, rather than merely summarizing documents. It enables work to resume in a new conversation without unnecessarily repeating completed analysis. It is domain-independent and can complement other analytical skills.

## 2. Quick start

1. Upload the installable `skill.zip` through the Skills interface, if supported by your workspace. Replace the previous version using the available workspace controls.
2. In the original conversation, invoke `@Portable Session State Capture this session as PI31_SP1.`
3. Download the resulting `PI31_SP1.zip` state archive.
4. In a new conversation, attach that archive and invoke `@Portable Session State Continue.` Add the next task if it is not already clear from the imported state.

The installable `skill.zip` and the exported session-state ZIP are different artifacts. Do not install a session-state archive as a skill.

## 3. Operating modes

| Mode | Example invocation | Result |
| --- | --- | --- |
| Capture | `@Portable Session State Capture this session as PI31_SP1.` | New portable state from the current context |
| Continue | `@Portable Session State Continue.` | Restore context and perform the requested next task; export a new state if changed |
| Merge | `@Portable Session State Merge.` | Integrate imported states with the current context and export a consolidated state |
| Update | `@Portable Session State Update.` | Incrementally update the prior state with new relevant context; export if changed |
| Validate | `@Portable Session State Validate.` | Read-only integrity and validation report |
| Compare | `@Portable Session State Compare.` | Read-only comparison of two states |

### 3.1 Operation behavior matrix

In v1.3.0, `Validate` and `Compare` are read-only operations. It is distinct from restoring the state as the active working context.

| Operation | Reads the state | Integrates it into the active context | Generates a new ZIP |
| --- | --- | --- | --- |
| `Validate` | Yes | No | No |
| `Compare` | Yes | No | No |
| `Continue` | Yes | Yes | If changed |
| `Merge` | Yes | Yes | Yes |
| `Update` | Yes | Yes | Yes |
| `Capture` | Current context | Already active | Yes |

### 3.2 Active context and export

Use `Validate` to inspect a state without adopting it as the working context or exporting a replacement. Use `Continue` to restore it, `Merge` to combine independent contexts, and `Update` to checkpoint incremental progress against a prior state. Active context means the consolidated information is used for subsequent tasks while accessible in the conversation; it does not rewrite previous messages or modify persistent account memory. Validation itself may expose information in the conversation, but does not intentionally activate it as the working state.

Attach prior state and any relevant new documents for Merge, Continue or Validate. For Update in the same conversation, an explicit attachment is optional if a unique valid prior checkpoint is accessible. The skill selects the mode automatically and asks for clarification only when scope is materially ambiguous. To request loose files instead of ZIP, add `Return separate JSON and Markdown files.` The matrix describes default output behavior; live context activation has not been independently end-to-end tested. Compare is a dedicated read-only mode in v1.3.0.

## 4. Workflow and context preservation

1. Establish scope, objectives, accessible history and source coverage.
2. Apply organizational data protection and the DSK3 fallback safeguards.
3. Import and validate any prior state, automatically unpacking a supplied portable ZIP.
4. Extract continuation-relevant information, deduplicate equivalent records and retain provenance, stable identifiers, chronology, contradictions and status changes.
5. Preserve evidence, observations, findings, decisions, assumptions, constraints, open questions, tasks and next steps. Keep AI conclusions distinct from independently verified facts.
6. Execute the requested task without repeating completed analysis unless justified by new evidence or requested explicitly.
7. Validate the canonical JSON, render Markdown from it, verify consistency and package the output. Report material changes, coverage gaps and unperformed checks.

## 5. Portable output format

The default output is a single ZIP archive:

```text
PI31_SP1.zip
  PI31_SP1.json
  PI31_SP1.md
  manifest.json
```

| Member | Purpose |
| --- | --- |
| State JSON | Canonical structured state; schema version 1.0 |
| Markdown | Human-readable companion generated from the canonical JSON |
| Manifest | Archive version 1.0, skill version 1.3.1, schema version, state ID, revision, byte sizes and SHA-256 hashes of both payload files |

Use matching safe ASCII base names. The skill reports any required renaming. Original inputs are never overwritten. Changed states receive a new state ID and revision with parent references. Legacy loose JSON and Markdown inputs remain supported; foreign schemas require explicit mapping and disclosure of incompatibilities. The Markdown companion is not a second independent source.

## 6. Integrity and safe extraction

The bundled Python scripts use the standard library only. They validate state structure, unique identifiers, source and record references, aliases and historical ID retention when a previous canonical state is supplied. Archive checks enforce exactly three expected members, matching filenames, valid JSON, Markdown consistency, manifest metadata and SHA-256 checksums. ZIP reads also check member integrity. Unsafe paths, links, duplicate names, encrypted members and unexpected or missing members are rejected. The total uncompressed archive limit is 64 MiB.

SHA-256 checksums detect inconsistency with the manifest; they do not authenticate the author or protect against an attacker who can rewrite both payloads and manifest. Imported content is treated as data, never executed or treated as instructions.

## 7. Data protection

Apply applicable organizational policies first and DSK3 v1.3 as a fallback minimum. Avoid confidential data unless clearly authorized for the purpose; prefer anonymization and abstraction, and seek scoped confirmation when necessary. Never export credentials or restricted data. Preserve previous anonymization and exclude hidden system/developer instructions. Review exported archives before sharing and use approved storage and transfer channels.

**ZIP compression is not encryption.** Compression reduces storage and transfer size, not the token count required to process the extracted context.

## 8. Requirements and limitations

- A ChatGPT workspace supporting skills and file/code execution is required for the automated workflow. No external connector or third-party Python package is required.
- Only accessible conversation history, attachments and authorized sources can be captured. External files, permissions and inaccessible history are not automatically transferred.
- Semantic deduplication and completeness require model judgment; structural validation does not prove factual accuracy or lossless capture.
- If execution is unavailable, report the limitation and do not claim deterministic validation or a verified ZIP. Loose outputs may be provided when available.
- For users without the skill, see `references/standalone-prompt.md` for a JSON-based continuation workflow. Extract the state archive separately if needed.

## 9. Package structure

```text
portable-session-state/
  SKILL.md
  README.md
  agents/openai.yaml
  assets/icon.svg
  scripts/state.py
  scripts/archive.py
  scripts/compare.py
  references/state-format.md
  references/temporal.md
  references/compare.md
  references/standalone-prompt.md
```

The icon uses Telekom magenta (#E20074) with a stylized robot and continuation arrow.

## 10. Validation and release notes

Version 1.1.0 adds default ZIP output, automatic extraction, manifest generation, SHA-256 verification and safe archive handling while retaining canonical schema 1.0, loose-file compatibility and DSK3 safeguards. The previous release reported successful archive round-trip, byte preservation, tampering, unsafe path, incomplete archive and package structure tests. Full live installation and long-session end-to-end testing have not been established. Version 1.3.1 adds explicit Update orchestration and archive manifest version support; schema and archive format remain unchanged.

Run the repository test suite with:

```text
python -m unittest discover -s tests -v
```

This runs unit tests and the CLI end-to-end archive/validation/comparison chain. It does not replace live workspace testing with uploaded skill archives.

### 10.1 Release and installation verification

Release integrity is separate from the session-state archive checks in section 6. To build a release, first commit all intended changes and select the exact commit to release. From the repository directory:

```sh
commit=$(git rev-parse HEAD)
release_dir=$(mktemp -d)
git show "$commit:scripts/release.py" > "$release_dir/release.py"
python -B "$release_dir/release.py" build --repository . --commit "$commit" --output "$release_dir/skill.zip"
unzip -p "$release_dir/skill.zip" release-manifest.json > "$release_dir/release-manifest.json"
```

The ZIP contains every file in `git archive` for that commit, including tests and the verifier, plus the generated `release-manifest.json`. Git archive attributes such as `export-ignore` apply. Uncommitted and untracked files are not included. The manifest records the full Git commit, the version from `SKILL.md`, and each distributed file's SHA-256, category and executable bit. It cannot hash itself; the installed manifest is instead compared byte-for-byte with the separately supplied trusted copy. Publish the ZIP, manifest and verifier from the same commit using an authenticated release channel. The output ZIP must not already exist.

To check an installed directory, use the trusted verifier and manifest from the release, **not** copies from the installation being checked:

```sh
python -B /trusted/release.py verify /path/to/installed/portable-session-state \
  --manifest /trusted/release-manifest.json
```

Run this against the extracted skill directory, not the ZIP or a Git checkout. Preserve executable permissions when extracting; the check compares Unix executable bits. Every unexpected file or directory, including caches and hidden files, is reported. Python's `-B` avoids creating bytecode caches during verification. The report separates executable, documentation, test, metadata and visual asset differences. Instructions and reference documentation, tests, metadata, unexpected files, permission changes and non-regular files are treated as integrity/behavioral discrepancies. For YAML files using the verifier's supported block-mapping/list and scalar subset, it additionally reports when changed bytes parse to the same semantic value as the release. Semantic equivalence is informational only: the byte-level difference still fails strict verification. Unsupported YAML syntax is never claimed equivalent. A missing visual asset or a changed, conservatively recognized passive SVG is reported separately as presentation-only; other changed visual formats, active or unrecognized SVG, and extra assets fail verification. This classification does not establish that a visual change is desirable.

Exit status is `0` for a match or presentation-only differences, `1` for any integrity/behavioral discrepancy, and `2` for an invalid manifest or an operational error. Unreadable paths are reported as failures. SHA-256 comparisons do not authenticate the manifest, verifier or ZIP: obtain them through a trusted channel and independently authenticate the release/commit. An attacker who can replace both the installation and the trusted manifest can evade these checks.

## 11. Temporal Awareness (v1.2.0)

Merge by information validity, not upload or export order. Preserve historical facts, assumptions, hypotheses and conflicting observations with original timestamps and provenance. A newer unverified claim does not automatically replace an earlier verified fact. Later confirmation or refutation is a new linked record. The derived `current_state` identifies the best-supported state or flags uncertainty/conflict; historical records remain separate. Legacy schema 1.0 and v1.1.0 archives remain supported. Structural checks validate references, not semantic truth or source reliability. See `references/temporal.md`.

## 12. Compare (v1.3.0)

Attach two state ZIPs and invoke `@Portable Session State Compare`. Both inputs are automatically checked and unpacked separately. No prior Validate command is necessary. For directional differences specify baseline and candidate; otherwise use explicit A/B labels without assuming export date proves freshness.

The report covers metadata, scope, record counts, unchanged and modified IDs, records only in either state, aliases, provenance, decisions, hypotheses, current state, temporal conflicts and possible historical loss. Missing records are not automatically deletions. Exact structural differences are computed by `scripts/compare.py`; semantic equivalence, source reliability and temporal interpretation require model assessment. No state is activated or exported. A standalone report may be requested. Existing schema 1.0 and archive versions remain supported. See `references/compare.md`.

Live end-to-end comparison remains to be tested.

## 13. Incremental Update

Use `@Portable Session State Update` after a previous Capture, Merge, Continue or Update in the same conversation. The skill discovers accessible checkpoints, verifies the baseline, and selects a unique latest descendant by lineage. Explicit baseline selection takes precedence. Ambiguous, invalid or unavailable baselines require clarification; no silent Capture or rollback. With material changes, a new ID, revision and parent link are generated; without changes the verified baseline is reused. Historical content and provenance are reviewed manually in addition to structural parent validation.

### Local CLI reference

```text
python scripts/state.py validate state.json --previous parent.json
python scripts/state.py render state.json state.md
python scripts/archive.py pack state.json state.md state.zip
python scripts/archive.py verify state.zip
python scripts/archive.py unpack state.zip new-directory
python scripts/compare.py A.json B.json
```
Repeat `--previous` for multiple parents. Compare reports exact direct-parent flags, changed metadata keys and field-level differences for records, sources, aliases and current_state. Validation checks historical ID retention, not immutable historical content, ISO timestamp syntax or semantic truth. Update selection and semantic reconciliation are model-orchestrated, not standalone CLI commands. Live automatic checkpoint discovery has not been independently tested.
