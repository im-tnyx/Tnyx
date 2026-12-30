# Mobile previews and Android QA builds

Use Node 24.22.3 and the repository's pinned pnpm 10.34.10. Commands below run at the repository root. The mobile app lives in `apps/mobile`.

## Expo identity

`EXPO_OWNER`, `EXPO_SLUG`, and `EAS_PROJECT_ID` are public GitHub repository variables and the sole hosted Expo project configuration. The environment-free manual `admit` job and automatic main `check` job read `${{ vars.NAME }}`, validate the values, and pass them as job outputs to their protected publishers. This prevents same-named variables in `eas-preview-trusted` from silently shadowing the admitted repository values. Local wrappers for other operations may use the environment or read missing values through the authenticated GitHub CLI repository-variables API; the OTA, main-card and EAS build paths require all three directly in their hosted job environment and never fall back to local app configuration. The shared runtime validator checks their syntax and resolved preview app configuration. Before credentialed publication or EAS build, the trusted publisher queries authenticated Expo project metadata and requires the project ID and full name to match those variables. It rechecks hosted identity after OTA or main-card publication. Missing or conflicting values fail closed. The Owner has confirmed the variables exist, but their values and hosted project ownership have not been independently verified in this candidate. Administrators can change repository variables, so these checks establish runtime consistency rather than an independent immutable identity pin; changes to variables require separate Owner review and operational verification. An already admitted run retains its variable snapshot, so administrators must drain or cancel in-flight runs when changing Expo variables; the change does not revoke a run atomically. No project owner, slug, or UUID is hardcoded in repository source. Nothing writes GitHub variables or secrets.

`config/expo-project.json` contains only app identifiers: QA/preview `dev.tnyx.preview`, production `com.tnyx`. `TNYX_APP_VARIANT` selects `preview` (default), `production`, or credential-free offline `qa`. The QA APK disables OTA and Android backups. `expo-updates` is pinned to the version recommended by the installed Expo SDK.

## Codespace Live

Open a Codespace on the branch you want to preview and run VS Code **Tasks Ã¢â€ â€™ Start Expo Runner**, or:

```sh
node scripts/codespaces/start-codespace-expo.mjs
```

The runner installs frozen pnpm dependencies and starts the existing Expo Go tunnel on port 8084. Use the QR/Expo URL from the terminal. Stop it with Ctrl+C before syncing:

```sh
node scripts/codespaces/pull-latest-pr.mjs 3
```

PR sync requires a clean checkout on that same open, owner-authored Tnyx PR branch. It verifies repository/owner IDs, captures and rechecks the exact head, and permits only a fast-forward. It never resets, stashes, switches branches, or discards work. Restart the runner afterward. A crashed runner can leave `apps/mobile/.expo/runner`; check its recorded PID and running processes before removing that directory manually.

After merging this setup, **Actions Ã¢â€ â€™ Codespaces Live** accepts `operation`: `codespaces_live` starts or wakes the runner in a dedicated owner Codespace on `main`, and `codespaces_stop` cleanly stops that dedicated Codespace and polls until `Shutdown` (`ALREADY_STOPPED` if already shut down). In the `codespaces-trusted` Environment set:

| Name                         | Value                                                                 |
| ---------------------------- | --------------------------------------------------------------------- |
| `CODESPACES_TOKEN`           | Secret with access to the dedicated Codespace and repository metadata |
| `TANIX_PREVIEW_CODESPACE`    | Actual Codespace name                                                 |
| `TANIX_PREVIEW_CODESPACE_ID` | Actual numeric Codespace ID                                           |

`false` or missing values stop remote launch/stop with an error. This does not affect manual local preview. Live now validates immutable target identity, explicitly starts a `Shutdown` Codespace through the API, and waits for verified `Available` state before SSH. Already-available or starting targets are not started again; unexpected states, changed identity and timeout stop the request. This bounded startup wait is not periodic PR refresh or automatic wake after Stop.

The remote checkout for `codespaces_live` must be `/workspaces/Tnyx`, clean and on `main`. The action verifies the selected Codespace's owner/repository, fast-forwards to the dispatched main SHA, and requests a detached runner. Open the Codespace terminal and read `apps/mobile/.expo/runner.log` for the actual startup outcome and QR. A launch request alone is not a running-preview verdict. Existing runner locks require manual inspection; the action never kills an editing session. Hosted PR-source execution for live Metro is deliberately absent; use a separate PR Codespace for local PR previews.

## EAS preview and automatic main Projects card

Merges/pushes to `main` run **Mobile CI** (`check` -> `publish_main_card`): the credential-free `check` job validates the repository, exports both Android and iOS SDK-runtime Expo Go bundles (`TNYX_APP_VARIANT=preview`), and uploads `tnyx-main-card-<sha>`. `publish_main_card` then uses the `eas-preview-trusted` Environment (`EXPO_TOKEN`), skips stale commits if `main` advanced, verifies the prepared artifact, project identity and unmapped destination, and publishes/verifies the `expo-go-preview` family branch (`exposdk:<sdkVersion>`). If no Expo branches exist, it may create the first card branch. If an existing non-card branch is first, it stops before publication because the EAS branch ordering contract is unverified. It does not reorder or delete branches.

After merge and verification of the configured Expo project identity, use **Actions Ã¢â€ â€™ EAS Preview**, choosing `publish_update`, `publish_draft_update`, or `build`. The old `update` and `draft_update` operation names are not accepted:

- `publish_update` requires an explicit open, same-repository, owner-authored **Ready** PR number based on current `main`. It rejects behind-main and non-source-only changes, selects the exact head/base, exports Android/iOS JS without `EXPO_TOKEN`, and publishes the verified artifact to `tnyx-preview`. Before publication, an existing `tnyx-preview` branch and channel must already have a single mapping to each other. The publisher checks this mapping again afterward and rejects any other mapped branch or channel. This is a preview destination, not production.
- `publish_draft_update` applies the same immutable admission and export path to an open **Draft** PR. Source-only scope permits `apps/mobile/(src|assets|tests)/*`, Markdown under `docs/` or `.ai/`, or `README.md`; dependency, config, workflow and native changes must land separately. It rejects symlinks/submodules in the source tree. The destination is `pr-draft-<PR>`, which must remain unmapped by any EAS channel before and after publication.
- Both OTA operations use `admit` Ã¢â€ â€™ credential-free `prepare_source` Ã¢â€ â€™ trusted `preview`. `prepare_source` verifies the exact clean PR checkout, then runs PR dependency installation, Expo config/export, lint, TypeScript and mobile tests inside a one-off, digest-pinned, unprivileged Docker container. It passes no GitHub token, Expo token, runner command file, Docker socket, trusted scripts or writable host bind into that container. After it exits, a trusted host step copies the export from a disposable Docker volume, rejects unsafe or excessive files, checks the resolved preview identity and SDK runtime against the unchanged trusted app dependency contract, and creates `source.json`, integrity metadata and a receipt bound to the admitted PR, run, main revision, lockfile and Expo variable snapshot. A failing test or capture prevents upload and publication. The publisher checks the exact artifact ID/digest, workflow origin, trusted receipt hash and downloaded files before `EXPO_TOKEN` is supplied to the publication step. It then retains the existing PR/main freshness, destination, hosted identity and post-publication checks. An EAS failure or failed postcheck may follow a server-side write: inspect the destination before retrying.
- This boundary establishes trusted admission, isolation from later host steps and transfer integrity. The untrusted PR build still produces the JS bundle; the receipt does **not** prove a reproducible build, independent source-to-bundle equivalence, application safety or native/device loading. The pinned Docker image, package registry and GitHub-hosted runner behavior require hosted acceptance. GitHub Artifact Attestations are not used and no new signing or administrative service is implied.
- `build` queues an internal cloud Android APK and returns an Expo build link; it uses EAS quota.

The `eas-preview-trusted` Environment supplies `EXPO_TOKEN`. All three identity variables come from repository variables. Only a fresh owner dispatch from current `main` is accepted for manual operations; rerun attempts are rejected. Preview retains the SDK runtime policy; production uses fingerprint runtime matching. Matching SDK versions alone does not prove native compatibility. OTA admission excludes native and dependency changes, and Android/iOS device loading remains unverified.

The automatic main-card publisher and manual EAS publisher use the same job-level `tnyx-expo-publication` concurrency group with `cancel-in-progress: false`. Credential-free preparation runs outside the lock. Once a publisher acquires it, source freshness, hosted identity and destination checks run again before mutation. GitHub Actions permits at most one running and one pending member per group; another pending run can replace the pending member, and execution is not FIFO. The lock does not promise delivery of every request or coordinate external Expo publishers. A cancelled pending main-card run requires the Owner to rerun the current main Mobile CI workflow; a cancelled pending manual request requires a fresh authorized dispatch and PR recheck. If a run began an external mutation or its outcome is unknown, inspect the Expo destination before any retry. Monitor Actions for cancelled/superseded runs; no automatic retry or reconciliation loop exists.

The pinned EAS CLI `branch:list` GraphQL query has no explicit ordering argument. The first-branch behavior observed in the reference project is not a documented Expo ordering guarantee. Consequently, manual Ready/Draft OTA stops before mutation whenever any `expo-go-preview` branch already exists: updating another branch could displace the Projects card. Main-card stops before mutation when a non-card branch is already first. Both paths inspect the relevant channel mappings and post-publication state; postchecks cannot undo an external write. This fail-closed compatibility gate needs separately authorized hosted proof or a revised destination design before both paths can be active in one Expo project. Production branches, channels and identities are outside these operations. The final three-workflow consolidation remains a separate task.

For local, credential-free preparation, install the separately locked EAS CLI without lifecycle scripts. Actual OTA publication and cloud build use the owner-dispatched workflow:

```sh
corepack pnpm install --frozen-lockfile
npm ci --prefix .github/preview-eas-cli --ignore-scripts --no-audit --no-fund
```

The hosted `build` wrapper rejects local execution, non-owner dispatches and project identity mismatches against the configured variables and authenticated Expo metadata. The EAS CLI lock/overrides remain a separate tool dependency graph from the pnpm app. The existing release-render guard is preserved: release-mode EAS APKs display **Development preview only**. Use Expo Go or the standalone debug QA APK to inspect Appearance/Welcome. No production app or production deployment is introduced.

## Standalone Android QA APK

The unpublished candidate uses **TNYX MOBILE BUILD** in the existing `mobile-qa-build.yml`, with `admit` â†’ isolated `build` â†’ optional protected `sign`. The [native workflow contract](native-workflow.md) owns inputs, trust boundaries, toolchain prerequisites, artifact-service binding, signing and failure recovery. No additional public workflow is introduced.

Inputs are `platform=android`, `mode=build`, `source=main|pr`, `signing=ephemeral|persistent-test`, `pr_number` and `expected_sha`. PR source requires both the PR number and exact lowercase forty-character SHA. Persistent-test is main-only. Trusted helpers stay on the admitted current main revision and application input comes from separate immutable Git blobs. Both main and PR compilation use the accepted bounded native container. Application installation, Expo plugins and Gradle do not execute on the trusted runner host in this workflow.

Preparation requires actual measured Linux Docker capacity and explicit hosted SDK acceptance through `ANDROID_SDK_LICENSE_ACCEPTED=android-sdk-license`. The 20 GiB free-space requirement exceeds standard-runner documented disk guarantees. Missing capacity or licensing fails visibly. No host-compilation fallback exists. See the [hosted prerequisites](native-workflow.md#hosted-toolchain-prerequisites) before a separately authorized activation.

The QA contract remains `dev.tnyx.preview`, embedded development JavaScript, disabled Metro host support, disabled backup/OTA, both 64-bit ABIs and static ELF/ZIP alignment/signature verification. Output contains `TNYX-debug.apk`, `SHA256SUMS`, `build-info.json` and trusted `provenance.json`. Upload ID/archive digest and the producer receipt hash bind downstream signing. Final artifacts retain seven days, intermediate signing inputs one day.

Persistent signing retains the protected `mobile-signing` environment and existing key configuration. Its credential-free pre-secret APK inspection is isolated. The signer rechecks source/artifact identity, receives only captured APK bytes and temporary test-key input, and exports success only after independent final verification and cleanup. Failed persistent signing produces no fallback final artifact. Fresh ephemeral keys do not guarantee upgrade compatibility. Actual hosted service, environment enforcement, Android installation/runtime and physical 16 KiB acceptance remain unverified.

The candidate cannot be dispatched from this unpublished PR under the trusted-main contract. Legitimate reviewed governance delivery to current main must precede separately authorized hosted acceptance. No dispatch or publication is performed by local integration.

## Validation and delivery gates

Mobile CI runs lint, TypeScript, existing mobile tests, preview/security tests, APK parser fixtures and formatting on PRs without secrets. Ready/Draft OTA and cloud build are manual `main` dispatches; the separate main-card publisher runs automatically on `main` pushes. No PR code runs with `EXPO_TOKEN`. First dispatch requires this PR to land on default `main`.

Protected workflow changes intentionally trigger **Attribution guard integrity**. The current active main ruleset has `bypass_actors=[]` and `current_user_can_bypass=never`. Current integrity failure leaves normal-delivery requirements unmet. Owner approval alone does not create an executable exception route. Follow the [native activation and governance gate](native-workflow.md#failure-recovery-and-activation) for separately authorized governance resolution and legitimate main delivery. No agent bypass, merge or settings change is performed. Attribution failures remain blocking. Independent review, required App checks, workflow activation and device acceptance remain separate from local validation.

## Owner activation checklist

The Expo Go **Projects card** is separate from Codespaces Live and native QA APKs. GitHub Project-board automation is outside this task.

1. Review the exact PR #3 candidate and independent findings. Required attribution must pass; protected workflow integrity remains a separate human-owner delivery gate. No agent may bypass or merge.
2. Privately verify repository variables `EXPO_OWNER`, `EXPO_SLUG`, `EAS_PROJECT_ID`; verify Environment names/scopes and required credential presence without sharing values.
3. After separately authorized delivery to main, inspect the main-push Mobile CI and its **Publish main Expo Go Projects card** job. Require both platform update IDs and matching current main in the job summary. A PR's skipped publisher is expected and proves no card publication.
4. Verify the new card on Android/iOS Expo Go. Preview publication success does not prove a physical phone opened it.
5. Separately authorize a Live/Stop test on the dedicated Codespace and an ephemeral Android QA build. Inspect runner logs/QR, verify shutdown after Stop, then verify APK hashes and real-device startup. Persistent signing requires its own configured protected Environment.

Do not dispatch these operations from the unmerged PR or change refs/protections to force activation. No actual Live launch, Expo publication or native build is claimed by local synthetic tests.

## Local native proof

The local implementation uses `scripts/native/isolated-qa.py` with host-side resource lifecycle tracking in `scripts/native/docker_lifecycle.py`. It requires Docker with Linux amd64 containers, BuildKit, 14 GiB available build memory and sufficient image/cache storage. The CLI accepts an exact source SHA and dedicated cache, work and output directories outside the repository. Verify the current PR head, local branch, origin, commit signature and working-tree inventory before invocation. Save a fresh raw-file manifest and verify all pinned archive checksums. The [current integration brief](../../.ai/tasks/active/pr3-native-build-integration.md) records the admitted revision and final frozen executor; [earlier acceptance](../../.ai/tasks/active/pr3-native-lifecycle-acceptance.md) remains historical. The earlier thirteen-path manifest is historical evidence for `d2d3136`, not admission for the current candidate.

```sh
python -I -B scripts/native/isolated-qa.py \
  --source-sha cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2 \
  --cache ../../storage/cache/Tnyx/native-toolchain \
  --work ../../storage/evidence/Tnyx/native-work \
  --output ../../storage/evidence/Tnyx/native-output \
  --accept-android-sdk-license
```

Acquire precisely the archives and catalog named by `scripts/native/toolchain/archives.json` and verify their committed SHA256 values. Android SDK, NDK, command-line tools, CMake and `repository2-3.xml` come from `https://dl.google.com/android/repository/`. The catalog supplies original package revisions, checksums and required license references. Gradle 9.4.1 comes from `https://downloads.gradle.org/distributions/`. Its wrapper JAR comes from Gradle commit `2d6327017519d23b96af35865dc997fcb544fb40`. pnpm 10.34.10 comes from its npm registry tarball, with registry SHA512 integrity checked during initial acquisition. The committed SHA256 inventory is the replay anchor.

`--accept-android-sdk-license` requires explicit Owner acceptance of the [Android SDK License Agreement](https://developer.android.com/studio/terms) for the intended local use. Historical acceptance is not permission for another environment. The Owner explicitly accepted the agreement for the current LocalCloud acceptance task. Image preparation imports the required packages' local metadata and the `android-sdk-license` acceptance from the pinned official catalog. It rejects additional license IDs. No host license store is mounted. The build then sees a fully prepared read-only SDK.

The Dockerfile pins official Node 24.22.3 and Temurin JDK 17.0.18+8 Linux amd64 manifests. Archives pin pnpm 10.34.10, Android platform 37.0 revision 2, build-tools 37.0.0/36.0.0, NDK 27.1.12297006, CMake 3.22.1, command-line tools build 15859902 and Gradle 9.4.1. The image installation runs without network access. Its context contains only the explicit trusted scripts and reviewed archives. The host's package caches and credentials are excluded.

Each execution records image build metadata, a bounded build log, the admitted source archive and the inspected container policy in its work directory. Its output directory records `lifecycle.json` (execution-scoped resource ownership, cleanup attempts and interruption/journal state), a host-generated `provenance.json`, and on receipt publication failure a separate `receipt-failure.json`. A successful output directory also contains the signed QA APK and `SHA256SUMS`. The receipt binds the source tree/SHA, lock digest, execution image ID (`toolchainImageId == toolchainManifestDigest` under Docker `--load`), execution identity, unsigned and signed APK digests, ephemeral certificate and independent inspection. Note that image context preparation normalizes `\r\n` to `\n`, so LF script hashes in provenance receipts can differ from raw CRLF Windows working-tree hashes (for example, `scripts/native/verify-apk.py`). Failure receipts preserve the observed error. Inspect the actual receipt before claiming a successful build. No automatic retry or publication is performed.

The earlier lifecycle and acceptance records remain [historical](../../.ai/tasks/active/pr3-native-lifecycle-acceptance.md). Current [workflow integration](../../.ai/tasks/active/pr3-native-build-integration.md) passed a fresh full final-runner build from `cf9d8c3`, five live scenarios, independent APK verification, synthetic signing and three independent reviews. The final executor stayed frozen throughout, closing the previous saved-policy-only qualification. The native workflow remains unpublished and hosted acceptance/physical-device testing remain pending.

The verifier defines native executable locations as `lib/{arm64-v8a,x86_64}/lib*.so` and managed executable entries as `classes.dex`, `classes2.dex` and subsequent DEX files. It rejects ELF/DEX/shebang payloads outside this inventory and additional `.so`, `.dex`, `.exe`, `.dll`, `.jar` or `.apk` paths. This is structural inspection of the defined QA contract. It does not prove semantic application safety or replace Android device startup, install/upgrade and 16 KiB page-size acceptance.

# Apple Ad Hoc QA activation

The executable `scripts/native/sign-ios.py sign` path is implemented but disabled by default. Enrollment and configuration are future Owner operations. No genuine Apple signature or physical iPhone installation has been accepted yet. Existing PR simulator and unsigned device artifacts are ordinary candidates and cannot enter this signer.

The workflow must first land through normal governance on trusted `main` and register there. Dispatch **TNYX MOBILE BUILD** from current `main`; it compiles a fresh main-only unsigned device app in one job, then authenticates the GitHub artifact, compiler receipt and executable hashes in a separate `mobile-signing` job. Moving main, reruns, a different workflow, PR sources and mismatched artifacts fail closed. No upload-artifact receipt alone confers signing authority.

1. Enroll the intended account/team in the [Apple Developer Program](https://developer.apple.com/programs/enroll/). This task does not purchase membership.
2. In Certificates, Identifiers & Profiles, register the explicit iOS App ID `dev.tnyx.preview`. Use the minimal capabilities supported by this foundation. App extensions, production `com.tnyx`, enterprise distribution and App Store delivery are outside this path.
3. [Register the physical iPhone](https://developer.apple.com/help/account/devices/register-a-single-device/) using its real UDID from Xcode Devices and Simulators. Keep the UDID private.
4. Create an Apple Distribution certificate with its private key on the Owner's Mac, export that identity as password-protected PKCS12, and create an [Ad Hoc provisioning profile](https://developer.apple.com/help/account/provisioning-profiles/create-an-ad-hoc-provisioning-profile/) for this App ID, distribution certificate and registered iPhone. The profile must have `get-task-allow=false`. Obtain the certificate SHA-256 from the DER certificate (`shasum -a 256 distribution.cer`), the Team ID from the account and the profile UUID from the verified profile. Do not paste private keys, passwords, profiles or UDIDs into a PR or chat.
5. Configure the existing protected GitHub **mobile-signing** environment. Retain required reviewers and main deployment restrictions. Set the values below; base64 is a transport encoding, not encryption. Review secret placement before activation. `IOS_DEVICE_UDID` is a secret to keep device identifiers out of repository variables and receipts.

| Kind     | Name                         | Value                                                     |
| -------- | ---------------------------- | --------------------------------------------------------- |
| Variable | `IOS_SIGNING_ENABLED`        | `false` until setup/review is complete; then exact `true` |
| Variable | `IOS_TEAM_ID`                | Ten-character Apple Team ID                               |
| Variable | `IOS_CERTIFICATE_SHA256`     | Lowercase SHA-256 of distribution certificate DER         |
| Variable | `IOS_PROFILE_UUID`           | UUID of the selected Ad Hoc profile                       |
| Variable | `IOS_BUNDLE_ID`              | `dev.tnyx.preview`                                        |
| Secret   | `IOS_CERTIFICATE_P12_BASE64` | Base64 of the exported PKCS12 identity                    |
| Secret   | `IOS_CERTIFICATE_PASSWORD`   | PKCS12 export password                                    |
| Secret   | `IOS_PROFILE_BASE64`         | Base64 of the downloaded Ad Hoc profile                   |
| Secret   | `IOS_DEVICE_UDID`            | Registered iPhone UDID contained in that profile          |

6. Enable `IOS_SIGNING_ENABLED=true` only after the protected configuration is reviewed. An explicit `ios_sign=true` dispatch is also required. The protected flag is checked before the step receiving PKCS12/profile secrets. No Apple account login, App Store Connect API key or Expo token is used.
7. Dispatch **TNYX MOBILE BUILD** from current `main`: `platform=ios`, `source=main`, `ios_target=device`, `ios_sign=true`, with empty `pr_number`. `expected_sha` may pin current main. The existing `signing` input controls Android only; it has no effect on Apple activation. For `platform=all`, choose Android `ephemeral` or `persistent-test` independently. iOS simulator plus Android persistent-test is supported with `ios_sign=false`. Apple activation with Android-only, simulator or PR source is rejected. Leaving `ios_sign=false` produces unsigned device output only and never loads Apple material.
8. Approve the protected job only after reviewing its exact source/run. The signer validates Apple-root CMS, selected certificate chain/expiry/fingerprint and Team ID, profile UUID/App ID/device eligibility, safe archive contents, and exact main artifact provenance. It signs nested code before the app with fixed entitlements, verifies each certificate/signature and app entitlements, packages `Payload/TNYX.app` as `TNYX-QA.ipa`, and emits the IPA SHA-256 plus a receipt. It restores the default/search keychains and removes private work before exposing the final artifact directory. Cleanup failure blocks upload.
9. Download `TNYX-iOS-QA-signed-<SHA>-<run>-1`; verify `SHA256SUMS` and `signing-receipt.json` against the intended run/source. On an Owner Mac, install the IPA using Xcode Devices and Simulators on the registered iPhone. Record installation, launch, rendered UI and functional QA separately. Do not infer device acceptance from `codesign` success.
10. Before certificate/profile expiry, disable `IOS_SIGNING_ENABLED`, renew/replace the distribution identity as necessary, regenerate the Ad Hoc profile including current devices, and update PKCS12/password/profile/pins together in the protected environment. Re-enable after review and run a fresh main build. Retain old receipts, never reuse an expired artifact, and revoke a compromised certificate through Apple.

The supported runner is `macos-26` with Xcode 26.4.1 and system Apple root certificates and native `security`, `codesign` and `openssl` tools. Missing Apple anchors, unsupported capabilities or changed profile signer role fail closed. CMS verification refers to the outer Apple-signed profile; current devices enforce the embedded DER profile and installation policy. [Apple TN3125](https://developer.apple.com/documentation/technotes/tn3125-inside-code-signing-provisioning-profiles) and [Apple's signature-format guidance](https://developer.apple.com/documentation/xcode/using-the-latest-code-signature-format) describe these platform constraints. This CLI packaging path still requires its first genuine Apple/device acceptance; it does not promise future Apple format compatibility without maintenance.
