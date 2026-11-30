# Versioning Policy — Agent Notary by XORAS

This document is the source of truth for version numbers in this repository. The current canonical version is **`5.0.0-rc.1`** (release candidate, not GA).

## 1. Semantic version policy

We follow Semantic Versioning (`MAJOR.MINOR.PATCH`) with an optional pre-release suffix:

- **MAJOR** — incompatible changes to the verifier contract, receipt format, or public API.
- **MINOR** — backward-compatible capability additions (new gates, new substrates, new verifier backends).
- **PATCH** — backward-compatible fixes that do not change the contract.
- **Pre-release suffix** — `-rc.N` for release candidates; `-alpha.N` / `-beta.N` for earlier milestones.

Pre-release versions are explicitly **not** generally available. They are for engineering evaluation and evidence reproduction.

## 2. RC and GA criteria

### Release candidate (`-rc.N`)

A version may be labeled `-rc.N` when:

- Local gates are green and a current `REALITY_GATE_RECEIPT.json` is on disk.
- The machine-readable manifest, citation, package manifest, and README all agree on the version.
- Known open items are documented in the README's *Evidence and limitations* section rather than hidden.

`5.0.0-rc.1` meets these criteria. It does **not** meet the GA criteria below.

### General availability (GA)

GA requires all of the following:

1. **All gates green in CI** — not only locally. The required checks (reality gate, production gates, writer gate, cockpit gate, doc-sync, WASM, formal proofs, CI-surface gate) must pass on CI for the release commit.
2. **Branch protection configured** — the required checks must be enforced as required status checks on the protected default branch. Workflows existing is insufficient.
3. **No blocking open items** — in particular, a non-zero golden groundedness `pass_rate` resolved to a documented threshold, external key custody and attestation binding addressed, and independent replication or a documented risk acceptance.
4. **Cockpit resolves to `VERIFIED`** with zero unresolved slots (or a formally accepted exception).

Until all four hold, the version remains a pre-release. There is no partial GA.

## 3. Component version alignment

The product and its substrates are versioned in lockstep for this release cycle:

| Component | Version |
| --- | --- |
| `agent-notary` | `5.0.0-rc.1` |
| `enterprise-context-blueprint` | `5.0.0-rc.1` |
| `upgp` (UPGP v5.0 Ultra) | `5.0.0-rc.1` |

A bump changes all three together. Divergence is only permitted with an explicit entry in `CHANGELOG.md` explaining why, and a corresponding note in `version.json`.

## 4. How to bump

1. Choose the new version under §1 and update `version.json` (`version` and each `components.*.version`).
2. Update `CITATION.cff` (`version` and `date-released`).
3. Update `package.json` (`version`).
4. Update `README.md` everywhere the version appears (status table, versioning section, badges).
5. Add or rename the `CHANGELOG.md` section; move it from `Unreleased` to a dated release only when GA criteria are met.
6. Re-run `python3 core/ops/scripts/enforce_doc_sync_gate.py` and confirm it exits 0. The gate requires the `v5.0` doc-sync string to remain in `README.md`.
7. Re-run `bash ops/scripts/reality_gate.sh` and confirm a current, passing receipt before announcing the bump.

## 5. Keeping the four files aligned

| File | Field | Authority |
| --- | --- | --- |
| `version.json` | `version`, `components.*.version` | Machine-readable manifest consumed by tooling |
| `VERSIONING.md` | stated canonical version | This policy document (source of truth) |
| `CITATION.cff` | `version`, `date-released` | Academic citation metadata |
| `package.json` | `version` | Node package metadata |
| `README.md` | status table, versioning section, badges | Human-facing surface (must retain `v5.0`) |

A version is not valid unless all five agree. The doc-sync gate checks the human-facing surface; the remaining alignment is a review responsibility enforced by §4.

**SSOT scope.** The root `version.json` is the machine-readable version SSOT for this project. `data/version.json` is unrelated legacy metadata describing a different product (`provider_devtools_extension`, `0.0.1`) and must not be used as a version source here.

## 6. Manifest integrity

`version.json` is an **unsigned manifest**. It carries a `generated_at` value derived deterministically from the HEAD commit time (documented in the file itself). No signature is claimed because none is produced. If the project later signs releases, this section and the manifest's `signature` field must be updated together.
