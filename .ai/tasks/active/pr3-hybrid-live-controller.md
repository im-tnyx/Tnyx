# PR3-HYBRID-LIVE-CONTROLLER-01

| Field | Record |
| --- | --- |
| Authority | Owner-approved offline controller/ledger/source/Expo worker adapters, synthetic validation, documentation; no credentials, tunnel, hosted write or publication |
| Root / branch / HEAD | `G:\LocalCloud\workspaces\Tnyx`; `feat/mobile-preview-and-qa-builds`; `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2` |
| Assignment | `/root` sole implementation writer; Engineering, Security and DevOps independent read-only scoped reviews |
| Starting candidate | 29 paths, exact raw hashes in external `starting-scope.json`; original paths preserved except authorized continuity/docs updates |
| Allowed paths | `scripts/codespaces/trust_ledger.py`, `trusted_source.py`, `owner_authorization.py`, `expo_worker.py`, `trusted_controller.py`, `trusted_controller_test.py`, `trusted_admission.py`, `trusted_admission_test.py`, `docs/development/codespace-isolation.md`, `.ai/current.md`, this brief |

## Current implementation

Controller-owned SQLite stores explicit grants, review decisions, revocation, one-start generation and durable session state. Source probe compares physical bytes with Git `HEAD` blobs and inventories prepared dependencies. Owner adapter validates exact authenticated hosted readback shapes but has no hosted client or authorization workflow. Trusted controller handles serial Live/Stop, restart cleanup, stale generation rejection, time and source checks, and an offline watchdog poll primitive. Standard Expo SDK58 worker adapter specifies the account-managed tunnel CLI without activating it.

The worker is a reviewed-source, Expo-authority co-residence model. It is not credential isolation. Existing `TrustedSession` remains an offline admission core; the new durable controller is a distinct candidate, not wired to hosted activation. No current source grant exists for real credential-bearing Live.

## Validation and remaining gate

Offline Linux Codespaces61/61, native59/59, Node37/37, attribution519/519, security33/33, governance8/8 plus committed21 document validation, mobile33/33, frozen install/replay, lint, typecheck and format passed on disposable snapshots after snapshot-only shell and formatter CRLF normalization. Three independent reviews found lifecycle, Docker absence and Git index bypass gaps; fixes were rereviewed. Exact results and manifest live in `G:\LocalCloud\storage\evidence\Tnyx\PR3-HYBRID-LIVE-CONTROLLER-01\20261226-local`.

Protected GitHub Owner/reviewer API implementation, separately protected supervisor and remote Codespace Stop, immutable dependency/image assembly, bounded preview-home and network profile, real Metro/Expo health and both physical devices remain unverified. No tunnel activation, staging, commit, push, PR or merge was authorized or performed. The task verdict is blocked on watchdog/session lifecycle deployment proof. The next bounded task is protected hosted authorization plus independently supervised dedicated worker/remote Stop acceptance before a separately authorized real Live proof.
