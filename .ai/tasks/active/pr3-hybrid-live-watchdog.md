# PR3-HYBRID-LIVE-WATCHDOG-01

| Field | Record |
| --- | --- |
| Authority | Owner-approved offline/local independent watchdog and session termination work; no real credentials, tunnel, remote Codespace or publication |
| Root / branch / HEAD | `G:\LocalCloud\workspaces\Tnyx`; `feat/mobile-preview-and-qa-builds`; `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2` |
| Assignment | `/root` sole implementation writer; Engineering, Security, DevOps independent read-only reviews |
| Starting candidate | 36 paths, outer SHA256 `cfccedb09bf0469414f53998cbbce711c53c9a1affe65f849397bd34e21d0221`; external starting scope and final manifest |
| Allowed paths | `scripts/codespaces/watchdog.py`, `watchdog_test.py`, `supervision.py`, `process_runtime.py`, `process_runtime_test.py`, `remote_stop.py`, `remote_stop_test.py`, `trusted_controller.py`, `trusted_controller_test.py`, `trust_ledger.py`, `expo_worker.py`, `docs/development/codespace-isolation.md`, `.ai/current.md`, this brief |

## Local implementation and validation

Watchdog checks, heartbeat, and emergency containment have bounded Linux child operations. Controller Live fails closed without independently verified Docker watchdog readback and binds exact worker identity. Ledger detects time rollback and stores heartbeat. Exact-generation Docker worker forbids restart and identifies its container ID. Synthetic Linux process fixture proves protected PID/start/boot identity, durable pre-exec launch handshake, graceful/forced child-process teardown and failed termination recovery. Remote Stop adapter is offline only and separates local Metro/tunnel teardown from verified target-specific Codespace shutdown. No custom transport infrastructure was added.

Local Linux Codespaces and full regression results are in `G:\LocalCloud\storage\evidence\Tnyx\PR3-HYBRID-LIVE-WATCHDOG-01\20261227-local`. A synthetic local Docker `--restart always` container restarted after 11.66s and was removed. This does not establish actual watchdog deployment inside the dedicated Codespace. Engineering, Security and DevOps scoped reviews reported no remaining confirmed in-scope defect after fixes; they did not certify hosted or physical-device behavior.

## Pending boundary

No protected watchdog executable/container and source bytes were deployed in the intended Codespace. Its Docker daemon persistence, health monitoring, worker/ledger principal separation, authenticated Owner and remote Stop adapters, real Expo/Metro health, network policy, and Android/physical iPhone acceptance remain unverified. Do not activate credential-bearing Live. No staging, commit, push, PR mutation or merge. Next bounded task: prove supported protected watchdog deployment and exact worker/remote Stop in the dedicated Codespace, then separately authorize controlled real Expo/device acceptance.
