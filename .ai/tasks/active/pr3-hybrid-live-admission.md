# PR3-HYBRID-LIVE-ADMISSION-01

| Field | Record |
| --- | --- |
| Phase | Independent Review complete; BLOCKED overlay on required broad validation and real trusted adapters |
| Authority | Owner-approved offline trust admission, lifecycle/tests/docs/continuity only; no hosted operation or publication |
| Root / branch / baseline | `G:\LocalCloud\workspaces\Tnyx`; `feat/mobile-preview-and-qa-builds`; `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2` |
| Assignment | `/root` sole writer; Engineering, Security, DevOps read-only reviewers |
| Preserved candidate | Original 26 paths recorded byte-for-byte in external `starting-scope.json` |
| Allowed paths | `scripts/codespaces/trusted_admission.py`, `trusted_admission_test.py`, `local_session.py`, `local_session_test.py`, `docs/development/codespace-isolation.md`, `.ai/current.md`, this brief |

## Contract and scoped implementation

Implement the offline admission layer from the six `PR3-HYBRID-ARCHITECTURE-01` deliverables. The trusted controller must own grant/issuer and source-probe authority outside the PR worker. Human-reviewed executable closure, exact source/identity, finite Owner grant, generation, revocation and serialized Stop are required. The test ledger and identities are synthetic; they issue no production authority. No Expo accounts, tunnels, GitHub/Codespace writes, cloud builds or devices are touched.

`local_session.py` remains the previous synthetic process-lifetime controller with caller-provided `eligible`; it is not the trusted Live entrypoint. `trusted_admission.py` adds `TrustedSession` with ledger/probe validation under the session lock and after startup. No real backend uses this yet. Existing native and OTA candidate files are preserved.

## Evidence, risks and handoff

Offline test and independent review results live outside Git at `G:\LocalCloud\storage\evidence\Tnyx\PR3-HYBRID-LIVE-ADMISSION-01\20261226-local`. Codespaces 38 and native synthetic 59 tests PASS; Engineering, Security and DevOps final offline-core reviews PASS. Broader OTA tests have two Windows symlink `EPERM` failures, attribution security Bash/WSL is `E_ACCESSDENIED`, and pinned pnpm/TypeScript packages are absent with registry DNS unavailable. This blocks full required regression acceptance. A protected durable ledger, authenticated Owner/reviewer assertion, complete source/dependency probe, worker boundary, independent watchdog and remote teardown remain unimplemented. No credential-bearing Live is authorized by this code. Hosted and physical Android/iPhone acceptance remains mandatory before PR3 merge.

Next bounded step is to rerun the unavailable regression matrix in an authorized Linux/Node environment with the pinned dependencies, preserving this exact candidate. After that, a separately approved trusted controller/worker integration needs actual issuer authentication, source attestation and independent lease/Stop. Synthetic tests cannot certify hosted behavior.
