# PR3-CODESPACE-ISOLATION-01

| Field | Record |
| --- | --- |
| Task ID / assignment ID | `PR3-CODESPACE-ISOLATION-01` / local foundation |
| Task phase | Self-Review/local evidence complete; BLOCKED overlay on supported Expo preview transport |
| Owner authority / scope | Local isolation implementation, credential-free synthetic experiments, local Docker and independent reviews. No remote Codespace lifecycle, credentialed Expo operation, public port, workflow activation, staging/commit/push/merge or policy change. |
| Observed base / head | `8d775806d392fbc4d098f3d41c0119fbed423940` / `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2`, branch `feat/mobile-preview-and-qa-builds`, Open/Draft PR3, 10 commits/55 published paths |
| Context / development / publication / security | Starting21-path manifest raw bytes verified. Latest published signature GitHub valid. New local prototype only; authenticated transport and actual Metro remain unverified. |
| Local workspace / competing writes | Owner LocalCloud `workspaces/Tnyx`; Codex `/root` sole writer; separate read-only reviewers. Native candidate preserved, only `.ai/current.md` intentionally updated among its21paths. |
| Current / pending work | Synthetic controller/runtime/tests and real local Docker evidence complete. Secure Expo Go transport blocked; actual Metro, WS/manifest/bundle/assets/device/remote proof not run. |

## Requirement and expected outcome

Create the minimum local session/isolation foundation without deploying the legacy host-user runner. Preserve completed native implementation, earlier evidence and all existing configuration. Full transport success requires supported credential separation and cannot follow from synthetic HTTP.

## Approved scope and decisions

New `scripts/codespaces/local_session.py`, `local_runtime.py`, `local_session_test.py` and [operational findings](../../../docs/development/codespace-isolation.md) are local-only. Existing workflows/codespace remote helpers, native executors/signing and OTA remain unchanged. The synthetic runtime mounts but does not execute exact committed PR3 archive. Observer eligibility is caller/mock input, no poller/scheduler created. State ownership is process-lifetime and restart reconciliation is unsupported. No Android APK rebuild is needed because its executor/policy did not change.

## Current checkpoint and contributions

Codex `/root` implemented the foundation. Independent Engineering/Security found persistence-before-cleanup and raised-health teardown defects, now corrected with fault tests. Symlink admission checks occur before resolution. Independent DevOps inspected pinned CLI58.1.25 and documented Expo/Codespaces authentication constraints. Reviews accept synthetic foundation scope only; no reviewer certifies Metro/Expo Go or remote Codespaces.

Starting manifest is `58dd934544bdbf97cd2a51eb04b5ec7b31509bb55d4267ed51db46c53d64066d`. External evidence lives under `evidence/Tnyx/PR3-CODESPACE-ISOLATION-01/20261226-local/`. Original21path state and prior native report remain preserved. Final report/manifest bind added paths and intentional router change.

## Validation and review

Final12 session unit tests PASS on Windows/Linux. Final local Docker run records eight event assertions including start/reuse, wrong runtime identity rejection, synthetic PR switch, Stop/restart, stale observer rejection and ineligible observer stop. Ten final-run resources independently absent, final state STOPPED, transport UNAVAILABLE. Earlier seven-flow runs are preserved separately. Controlled startup/cleanup/persistence/health failures and concurrent observer/Stop are unit fixtures, not all live daemon failures. No claim of complete crash recovery or full credential-store adversarial coverage.

Fresh broader Linux regression commands cover existing native59, admission3, mobile33, preview/provenance34, attribution519, security33, governance8, frozen install, ESLint/TypeScript/Prettier/YAML/Python syntax. Earlier in-task Linux session suite10 was followed by final focused12. Exact results/logs and independent review readbacks are outside Git. No native build repeated. Existing governance and hosted readiness blockers remain separate.

## Handoff

Primary verdict `BLOCKED — EXPO PREVIEW TRANSPORT`. Preserve cumulative candidate for `PR3-CODESPACE-LIVE-INTEGRATION-01`. First establish a supported private authenticated client route that keeps credentials outside PR runtime across manifest/bundle/assets/WebSockets. Then implement/verify actual immutable-source Metro, dependency/runtime network separation and remote controller lifecycle under separate authority. Do not activate old workflow or expose public ports to bypass this gate.
