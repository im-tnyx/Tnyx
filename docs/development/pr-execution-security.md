# PR execution security contract (local proof)

Status: **proposed; synthetic Android isolation probe only**. This document does not authorize a PR build workflow or claim an Android APK has been built.

## Shared boundary

Trusted admission must bind repository ID, PR number, exact head/base, run and attempt, workflow revision, requested operation and dependency lock digest before any PR code executes. A trusted process owns source selection, immutable checkout verification, container lifecycle, output capture and receipts. PR code, dependencies, Expo config/plugins and Gradle run only in the untrusted boundary. No token, credential helper, Actions command file, Docker socket, signing key, trusted script, writable trusted host path or unrelated device may cross that boundary. Inputs are read-only; writable work and output are disposable. Network, CPU, memory, PIDs, disk, time and output inventory require explicit bounds. On failure, terminate the entire untrusted process tree and reject all output. Capture only after termination, then independently inspect file type, path and size before hashing. A receipt must bind admitted identity, toolchain/image identity and captured hashes. Hosted artifact ID and digest must be bound by a separate trusted upload step.

| Capability | Boundary required | Current status |
|---|---|---|
| OTA export | Short-lived, credential-free source execution; trusted post-exit capture | Local candidate implementation; hosted acceptance pending |
| Android QA build | Short-lived native toolchain sandbox, bounded output, trusted APK capture and signing separation | Synthetic container probe only; no APK build |
| Codespace Metro | Long-running process/session isolation, credential-free transport, generation-bound control | Blocked pending separate proof |
| EAS Cloud Build | Authenticated submission independent from PR-controlled config and archive generation | Blocked at pinned CLI boundary |

## Android probe and its limits

`python3 -I -B scripts/native/isolation-proof.py` runs a pinned Node image with non-root UID, no network, read-only root/source, dropped capabilities, no-new-privileges, and CPU/memory/PID limits. The untrusted container uses a 2 MiB tmpfs-backed output volume and disabled Docker logging. A trusted, credential-free keeper maintains that volume mount while the untrusted container exits and is removed; a separate read-only inspector then rejects unexpected names, symlinks or oversized synthetic files before transfer. A synthetic host sentinel and Docker socket are not mounted. The result includes a host-generated synthetic receipt with placeholder identities. The fixture's `report.json` is untrusted observation data, not authorization evidence. These checks establish only the observed local fixture properties.

The tmpfs volume quota was observed on the local rootless Docker engine; its portability to GitHub runners is unverified. Source checkout and lock digest are represented by synthetic values rather than independently verified Git objects. Background-process and timeout adversarial cases remain untested. No Android SDK/NDK image, native compilation, APK verification, signing or GitHub-hosted runner test was completed. Neither a content hash nor a receipt proves semantic application safety or a reproducible build.

Before workflow integration, independently review a digest-pinned Android toolchain image and enforce disk/log/time bounds. Verify checkout and lock digest from trusted Git data. Build with PR execution isolated, terminate it, inspect captured APK bytes using hardened trusted capture, then generate a receipt tied to the actual run and artifact. Persistent-test signing remains main-only in a separate protected job; its key is never mounted into untrusted execution. Native verifier, signature, 16 KiB alignment and physical-device acceptance are separate gates.
