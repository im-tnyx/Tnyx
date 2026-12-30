# Mobile compiler security backlog

## IOS-COMPILER-01 — Accepted disposable macOS compiler risk

Owner decision for PR3-IOS-COMPILER-INTEGRATION-01: accept exact reviewed same-repository source compilation on a standard disposable GitHub-hosted macOS job. It provides job separation, not a hostile-code sandbox. Reviewed package scripts, Expo config/plugins, CocoaPods and Xcode phases can access runner filesystem, privileges and service credentials. No Apple/Expo/production/persistent signing secret is supplied, GitHub permissions are read-only and checkout credentials are not persisted. Compiler and signing jobs stay separate. Source is immutable and revalidated; output is untrusted data.

Deferred progressive hardening: restrict dependency egress where practical, make process cleanup robust against daemonized descendants, investigate stronger supported isolation only if the threat model requires it, and improve tamper-resistant capture. Same-runner self-reported hashes are observations, not independent provenance. These risks are accepted for the reviewed credential-free compiler route only; no protection weakening or Solo Owner authorization migration follows.

## IOS-COMPILER-02 — Native dependency replay

JavaScript dependencies use frozen pnpm lockfile and pinned tool versions. The first generated CocoaPods tree has no committed Podfile.lock, so its resolution is not frozen. Capture/review the resulting Podfile.lock, native artifacts and runner image; later pin a reviewed replay set in existing PR #3. Public dependency acquisition remains supply-chain and availability risk. Do not claim full reproducibility.

## IOS-SIGN-01 — Signing admission remains blocked

Before real Apple credential access, implement independently authenticated artifact service download/origin/bytes, Apple CMS/certificate/profile trust, nested-code signature/entitlement verification and a temporary keychain with unconditional cleanup/restoration. Simulator artifacts cannot be signed into installable IPAs. Current decoded metadata plans and unsigned archive structure checks do not satisfy these gates. No Apple secrets are mapped to the compiler or the inactive signing preflight.

## IOS-CAPTURE-01 — Broader native formats and lifecycle evidence

Current simulator capture supports a thin arm64/x86_64 app executable and thin or bounded universal arm64/x86_64 nested libraries with explicit LC_BUILD_VERSION simulator platform checks on every slice. It still rejects app extensions, nested apps, symlinks, malformed universal wrappers and unsupported binary formats. Validate actual React Native/Expo/Hermes output on the next hosted compile before extending formats further. Simulator runtime, physical-device acceptance, host-crash cleanup and independently authenticated build provenance remain unverified. The ordinary simulator artifact and same-runner receipt cannot become protected Apple signing input.

## IOS-SIM-RUNTIME-01 — Scoped launch diagnostics

The first hosted arm64 simulator app compiled, passed archive inspection and installed, but `simctl launch` produced an empty captured log and a generic failure category. Preserve the command exit/timeout/size metadata and verify a launched PID remains the expected app process before calling simulator smoke acceptance. Further app-specific crash reporting can be added only if the bounded launch outcome does not identify the fault; do not upload broad system logs or infer Apple signing failure without a diagnostic. The ordinary simulator artifact remains unsigned and cannot be promoted to protected signing input.
