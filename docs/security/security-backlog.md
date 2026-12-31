# Mobile compiler security backlog

## IOS-COMPILER-01 â€” Accepted disposable macOS compiler risk

Owner decision for PR3-IOS-COMPILER-INTEGRATION-01: accept exact reviewed same-repository source compilation on a standard disposable GitHub-hosted macOS job. It provides job separation, not a hostile-code sandbox. Reviewed package scripts, Expo config/plugins, CocoaPods and Xcode phases can access runner filesystem, privileges and service credentials. No Apple/Expo/production/persistent signing secret is supplied, GitHub permissions are read-only and checkout credentials are not persisted. Compiler and signing jobs stay separate. Source is immutable and revalidated; output is untrusted data.

Deferred progressive hardening: restrict dependency egress where practical, make process cleanup robust against daemonized descendants, investigate stronger supported isolation only if the threat model requires it, and improve tamper-resistant capture. Same-runner self-reported hashes are observations, not independent provenance. These risks are accepted for the reviewed credential-free compiler route only; no protection weakening or Solo Owner authorization migration follows.

## IOS-COMPILER-02 â€” Native dependency replay

JavaScript dependencies use frozen pnpm lockfile and pinned tool versions. The first generated CocoaPods tree has no committed Podfile.lock, so its resolution is not frozen. Capture/review the resulting Podfile.lock, native artifacts and runner image; later pin a reviewed replay set in existing PR #3. Public dependency acquisition remains supply-chain and availability risk. Do not claim full reproducibility.

## IOS-SIGN-01 â€” Signing admission remains blocked

Before real Apple credential access, implement independently authenticated artifact service download/origin/bytes, Apple CMS/certificate/profile trust, nested-code signature/entitlement verification and a temporary keychain with unconditional cleanup/restoration. Simulator artifacts cannot be signed into installable IPAs. Current decoded metadata plans and unsigned archive structure checks do not satisfy these gates. No Apple secrets are mapped to the compiler or the inactive signing preflight.

## IOS-CAPTURE-01 â€” Broader native formats and lifecycle evidence

Current simulator capture supports a thin arm64/x86_64 app executable and thin or bounded universal arm64/x86_64 nested libraries with explicit LC_BUILD_VERSION simulator platform checks on every slice. It still rejects app extensions, nested apps, symlinks, malformed universal wrappers and unsupported binary formats. Validate actual React Native/Expo/Hermes output on the next hosted compile before extending formats further. Simulator runtime, physical-device acceptance, host-crash cleanup and independently authenticated build provenance remain unverified. The ordinary simulator artifact and same-runner receipt cannot become protected Apple signing input.

## IOS-SIM-RUNTIME-01 â€” Scoped launch diagnostics

The first hosted arm64 simulator app compiled, passed archive inspection and installed, but `simctl launch` produced an empty captured log and a generic failure category. Preserve the command exit/timeout/size metadata and verify a launched PID remains the expected app process before calling simulator smoke acceptance. Further app-specific crash reporting can be added only if the bounded launch outcome does not identify the fault; do not upload broad system logs or infer Apple signing failure without a diagnostic. The ordinary simulator artifact remains unsigned and cannot be promoted to protected signing input.

## IOS-DEVICE-QA-01 — Signing prerequisites

Ordinary reviewed PR device compilation produces an unsigned arm64 candidate, never protected signing input. The existing main-only signing admission remains required. A signed QA IPA needs Apple Developer membership, the preview App ID capabilities, a distribution certificate/private key, a valid Ad Hoc provisioning profile containing registered iPhone UDIDs, protected signing configuration and authenticated artifact provenance. No Apple or Expo credential is needed for compilation. The executable signer implements artifact capture, Apple CMS verification and temporary-keychain execution. Activation remains disabled by default; genuine Apple and physical-device acceptance are pending. Before implementing or using real signing, the Owner must select an eligible trusted-main source after merge, or explicitly approve a separately reviewed pre-merge signing trust contract. No PR artifact can be promoted by inspection alone. Standard execution would verify profile and certificate, create a temporary keychain, sign nested frameworks inside-out and the app with fixed entitlements, verify with codesign, package an IPA, restore the keychain search list and delete temporary credentials. No credential access or signing is authorized by this compilation task.

## IOS-SIGN-ACTIVATION-01 - Genuine Apple acceptance

The executable QA signer is implemented and tested with synthetic fixtures and mocked Apple commands. Outer Apple profile CMS, certificate chain/pin, exact main artifact provenance, device eligibility, nested signatures and keychain restoration are checked before final IPA delivery. Genuine Apple-issued material, current-device DER profile policy, real signing, installation and first launch remain activation acceptance gates. The existing main-only workflow must land and register through normal governance before it can run. The PR candidate artifact remains ineligible. Normal command failures run cleanup; abrupt runner loss or SIGKILL cannot execute a `finally` block and relies on disposable hosted runner destruction. Optional future hardening includes streaming command-output caps, revocation policy beyond the system verifier, and stronger independently attested compiler provenance. None changes the current trusted-main requirement.

## ANDROID-MEMORY-01 - Bounded standard-runner experiment

The hosted Android validation uses a consistent 13 GiB builder/no-swap limit, 14 GiB available-memory gate and 15 GiB total-memory target with existing 512 MiB tolerance. The 1 GiB difference covers proxy 256 MiB, keeper 128 MiB, output tmpfs 512 MiB and 128 MiB additional margin. Builder work/tmp tmpfs pages count inside its cgroup. Historical successful 14 GiB runs have no retained peak measurement, so 13 GiB remains a bounded experiment until actual hosted evidence. Fixed-path cgroup samples record peak/events where readable and count unavailable samples; values observed by a process inside the candidate container are diagnostics, not independent attestation or a guaranteed terminal peak. Final Docker exit/OOM status is retained. No isolation, no-swap, artifact or identity checks are relaxed. Future capacity tuning must use measured outcomes and preserve lifecycle cleanup.

## LIVE-READINESS-01 - Remaining acceptance and control assembly

The PR3 candidate now assembles authenticated Owner/main-run/request-artifact admission, Solo Owner v2, exact source/frozen dependencies, bounded public Metro/bundle/assets health, generation-specific Expo homes and independent watchdog/Stop. Local Linux/root and real Docker lifecycle fixtures are evidence, not hosted acceptance. Actual protected installation, dedicated Codespace lifecycle proof and physical Android/iPhone Expo Go acceptance remain activation gates under the Owner-approved post-merge sequencing. Credential-bearing Live stays disabled until those gates and explicit protected activation pass. Confirmed credential/privilege defects block activation; they are not deferred hardening.

Trusted root administration and controller Docker authority remain part of the approved boundary. Reviewed source can read/exfiltrate worker Expo account state; per-generation home removal is not revocation of copied Expo credentials. Require explicit residual-risk acceptance for each exact reviewed source. Optional later hardening includes stronger independent attestation, account-session revocation integration, host-loss evidence and tighter dependency egress. No custom authorization service or external ledger is required. Historical bootstrap-manifest.json is an old proposal, not the current candidate closure; fresh exact candidate/install manifests govern delivery.

## LIVE-TOOLS-01 - Small QR formatting dependency

Managed session URLs are rendered locally with pure-Python qrcode8.2 using its SHA256-pinned wheel, no transitive dependencies, no account token and no external QR web service. This is a workflow formatting tool, not an app/runtime/signing dependency. Keep its wheel pin reviewed; do not replace it with an unpinned npx/pip download or send session URLs to third-party QR services. The renderer is validated with a synthetic URL; actual hosted QR/phone scanning remains acceptance.

## EAS preview credential exposure

Each approved source SHA may be evaluated during authenticated EAS CLI execution and may run build hooks on Expo's preview workers. Restrict the token and remote Android credentials to preview work. Record the reviewed SHA, remove its protected approval after the run and rotate preview credentials on suspected exposure. Reassess this decision if Expo offers a Git-ref build route with equivalent artifact verification and narrower credential access.
