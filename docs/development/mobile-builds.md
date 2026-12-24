# Mobile previews and Android QA builds

Use Node 24.22.3 and the repository's pinned pnpm 10.34.10. Commands below run at the repository root. The mobile app lives in `apps/mobile`.

## Expo identity

`EXPO_OWNER`, `EXPO_SLUG`, and `EAS_PROJECT_ID` are public GitHub repository variables and the sole hosted Expo project configuration. The environment-free manual `admit` job and automatic main `check` job read `${{ vars.NAME }}`, validate the values, and pass them as job outputs to their protected publishers. This prevents same-named variables in `eas-preview-trusted` from silently shadowing the admitted repository values. Local wrappers for other operations may use the environment or read missing values through the authenticated GitHub CLI repository-variables API; the OTA, main-card and EAS build paths require all three directly in their hosted job environment and never fall back to local app configuration. The shared runtime validator checks their syntax and resolved preview app configuration. Before credentialed publication or EAS build, the trusted publisher queries authenticated Expo project metadata and requires the project ID and full name to match those variables. It rechecks hosted identity after OTA or main-card publication. Missing or conflicting values fail closed. The Owner has confirmed the variables exist, but their values and hosted project ownership have not been independently verified in this candidate. Administrators can change repository variables, so these checks establish runtime consistency rather than an independent immutable identity pin; changes to variables require separate Owner review and operational verification. An already admitted run retains its variable snapshot, so administrators must drain or cancel in-flight runs when changing Expo variables; the change does not revoke a run atomically. No project owner, slug, or UUID is hardcoded in repository source. Nothing writes GitHub variables or secrets.

`config/expo-project.json` contains only app identifiers: QA/preview `dev.tnyx.preview`, production `com.tnyx`. `TNYX_APP_VARIANT` selects `preview` (default), `production`, or credential-free offline `qa`. The QA APK disables OTA and Android backups. `expo-updates` is pinned to the version recommended by the installed Expo SDK.

## Codespace Live

Open a Codespace on the branch you want to preview and run VS Code **Tasks → Start Expo Runner**, or:

```sh
node scripts/codespaces/start-codespace-expo.mjs
```

The runner installs frozen pnpm dependencies and starts the existing Expo Go tunnel on port 8084. Use the QR/Expo URL from the terminal. Stop it with Ctrl+C before syncing:

```sh
node scripts/codespaces/pull-latest-pr.mjs 3
```

PR sync requires a clean checkout on that same open, owner-authored Tnyx PR branch. It verifies repository/owner IDs, captures and rechecks the exact head, and permits only a fast-forward. It never resets, stashes, switches branches, or discards work. Restart the runner afterward. A crashed runner can leave `apps/mobile/.expo/runner`; check its recorded PID and running processes before removing that directory manually.

After merging this setup, **Actions → Codespaces Live** accepts `operation`: `codespaces_live` starts or wakes the runner in a dedicated owner Codespace on `main`, and `codespaces_stop` cleanly stops that dedicated Codespace and polls until `Shutdown` (`ALREADY_STOPPED` if already shut down). In the `codespaces-trusted` Environment set:

| Name                         | Value                                                                 |
| ---------------------------- | --------------------------------------------------------------------- |
| `CODESPACES_TOKEN`           | Secret with access to the dedicated Codespace and repository metadata |
| `TANIX_PREVIEW_CODESPACE`    | Actual Codespace name                                                 |
| `TANIX_PREVIEW_CODESPACE_ID` | Actual numeric Codespace ID                                           |

`false` or missing values stop remote launch/stop with an error. This does not affect manual local preview. Live now validates immutable target identity, explicitly starts a `Shutdown` Codespace through the API, and waits for verified `Available` state before SSH. Already-available or starting targets are not started again; unexpected states, changed identity and timeout stop the request. This bounded startup wait is not periodic PR refresh or automatic wake after Stop.

The remote checkout for `codespaces_live` must be `/workspaces/Tnyx`, clean and on `main`. The action verifies the selected Codespace's owner/repository, fast-forwards to the dispatched main SHA, and requests a detached runner. Open the Codespace terminal and read `apps/mobile/.expo/runner.log` for the actual startup outcome and QR. A launch request alone is not a running-preview verdict. Existing runner locks require manual inspection; the action never kills an editing session. Hosted PR-source execution for live Metro is deliberately absent; use a separate PR Codespace for local PR previews.

## EAS preview and automatic main Projects card

Merges/pushes to `main` run **Mobile CI** (`check` -> `publish_main_card`): the credential-free `check` job validates the repository, exports both Android and iOS SDK-runtime Expo Go bundles (`TNYX_APP_VARIANT=preview`), and uploads `tnyx-main-card-<sha>`. `publish_main_card` then uses the `eas-preview-trusted` Environment (`EXPO_TOKEN`), skips stale commits if `main` advanced, verifies the prepared artifact, project identity and unmapped destination, and publishes/verifies the `expo-go-preview` family branch (`exposdk:<sdkVersion>`). If no Expo branches exist, it may create the first card branch. If an existing non-card branch is first, it stops before publication because the EAS branch ordering contract is unverified. It does not reorder or delete branches.

After merge and verification of the configured Expo project identity, use **Actions → EAS Preview**, choosing `publish_update`, `publish_draft_update`, or `build`. The old `update` and `draft_update` operation names are not accepted:

- `publish_update` requires an explicit open, same-repository, owner-authored **Ready** PR number based on current `main`. It rejects behind-main and non-source-only changes, selects the exact head/base, exports Android/iOS JS without `EXPO_TOKEN`, and publishes the verified artifact to `tnyx-preview`. Before publication, an existing `tnyx-preview` branch and channel must already have a single mapping to each other. The publisher checks this mapping again afterward and rejects any other mapped branch or channel. This is a preview destination, not production.
- `publish_draft_update` applies the same immutable admission and export path to an open **Draft** PR. Source-only scope permits `apps/mobile/(src|assets|tests)/*`, Markdown under `docs/` or `.ai/`, or `README.md`; dependency, config, workflow and native changes must land separately. It rejects symlinks/submodules in the source tree. The destination is `pr-draft-<PR>`, which must remain unmapped by any EAS channel before and after publication.
- Both OTA operations use `admit` → credential-free `prepare_source` → trusted `preview`. `prepare_source` verifies the exact clean PR checkout, then runs PR dependency installation, Expo config/export, lint, TypeScript and mobile tests inside a one-off, digest-pinned, unprivileged Docker container. It passes no GitHub token, Expo token, runner command file, Docker socket, trusted scripts or writable host bind into that container. After it exits, a trusted host step copies the export from a disposable Docker volume, rejects unsafe or excessive files, checks the resolved preview identity and SDK runtime against the unchanged trusted app dependency contract, and creates `source.json`, integrity metadata and a receipt bound to the admitted PR, run, main revision, lockfile and Expo variable snapshot. A failing test or capture prevents upload and publication. The publisher checks the exact artifact ID/digest, workflow origin, trusted receipt hash and downloaded files before `EXPO_TOKEN` is supplied to the publication step. It then retains the existing PR/main freshness, destination, hosted identity and post-publication checks. An EAS failure or failed postcheck may follow a server-side write: inspect the destination before retrying.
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

After merge, use **Actions → TNYX Android QA APK** on `main` (`admit` -> `build` -> optional `sign`). Dispatch accepts `source` (`main` or `pr`), `signing` (`ephemeral` or `persistent-test`), optional `pr_number` (when `source` is `pr`), and optional `expected_sha` (exact 40-char HEAD check). When `source` is `pr`, the PR must be an open same-repository owner PR targeting current `main` with no behind commits; trusted orchestration stays on `main` while the isolated `_qa_src` PR checkout builds only with `ephemeral` signing (`persistent-test` is restricted to `main`). This is a GitHub-hosted native compile, with no EAS cloud build quota. Android only; release and iOS signing/builds are outside this workflow.

The workflow uses Ubuntu 24.04, Node 24.22.3, JDK 17, SDK platform 37.0, build tools 37/36, NDK 27.1.12297006, CMake 3.22.1, and checksum-pinned Gradle 9.4.1. The locked Expo template generates `apps/mobile/android` in the disposable runner. A development bundle (`--dev true`) preserves `__DEV__`; the generated native host explicitly disables Metro dev support and consumes that embedded bundle. The SDK's local-network startup request is suppressed only in this disposable QA dependency copy. No application source guard is removed.

| Signing input     | Behavior                                                                                  |
| ----------------- | ----------------------------------------------------------------------------------------- |
| `ephemeral`       | Fresh run-local debug key; no `mobile-signing` credentials or enablement needed           |
| `persistent-test` | Build with a fresh key, then independently verify and re-sign in a separate protected job |

For persistent signing, the `mobile-signing` Environment needs `MOBILE_SIGNING_ENABLED=true`, lowercase 64-character hex `ANDROID_CERT_SHA256` (no colons), and secrets `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`. The signer rechecks current main before key access and before upload. It installs no application/npm dependencies and executes no APK code. Missing values fail; there is no fallback from persistent mode to an ephemeral final artifact. iOS secrets are unused.

The verifier checks the APK's signature/certificate, package/debug flag, disabled backup/OTA, absent Metro local-network permission, development bundle, both `arm64-v8a` and `x86_64`, every native library's ELF architecture and 16 KiB LOAD alignment, and ZIP page alignment. The artifact ZIP includes `TNYX-debug.apk`, `SHA256SUMS`, and `build-info.json`. Verify `sha256sum --check SHA256SUMS` after extracting. Final artifacts request seven-day retention; persistent signing inputs request one day. Failed signing leaves an intermediate explicitly labeled as input only.

Fresh ephemeral keys cannot upgrade an installation signed by a previous run. Persistent upgrades require the same verified certificate. Do not automatically uninstall the app or clear its data. Physical Android startup, offline restart, UI/fonts/accessibility, and real install/upgrade behavior need device acceptance. For the hosted workflow, no APK success is claimed before an actual hosted build passes (see [Local native proof](#local-native-proof) for the separate local proof boundary).

## Validation and delivery gates

Mobile CI runs lint, TypeScript, existing mobile tests, preview/security tests, APK parser fixtures and formatting on PRs without secrets. Ready/Draft OTA and cloud build are manual `main` dispatches; the separate main-card publisher runs automatically on `main` pushes. No PR code runs with `EXPO_TOKEN`. First dispatch requires this PR to land on default `main`.

Adding workflows intentionally triggers **Attribution guard integrity**. Only the human Owner may personally execute an eligible integrity-only exception after reviewing the exact head and all other gates; the agent does not bypass, merge, or change settings. Attribution failures remain blocking. Independent review, App checks, workflow activation and device acceptance are separate from local validation.

## Owner activation checklist

The Expo Go **Projects card** is separate from Codespaces Live and native QA APKs. GitHub Project-board automation is outside this task.

1. Review the exact PR #3 candidate and independent findings. Required attribution must pass; protected workflow integrity remains a separate human-owner delivery gate. No agent may bypass or merge.
2. Privately verify repository variables `EXPO_OWNER`, `EXPO_SLUG`, `EAS_PROJECT_ID`; verify Environment names/scopes and required credential presence without sharing values.
3. After separately authorized delivery to main, inspect the main-push Mobile CI and its **Publish main Expo Go Projects card** job. Require both platform update IDs and matching current main in the job summary. A PR's skipped publisher is expected and proves no card publication.
4. Verify the new card on Android/iOS Expo Go. Preview publication success does not prove a physical phone opened it.
5. Separately authorize a Live/Stop test on the dedicated Codespace and an ephemeral Android QA build. Inspect runner logs/QR, verify shutdown after Stop, then verify APK hashes and real-device startup. Persistent signing requires its own configured protected Environment.

Do not dispatch these operations from the unmerged PR or change refs/protections to force activation. No actual Live launch, Expo publication or native build is claimed by local synthetic tests.

## Local native proof

The local implementation uses `scripts/native/isolated-qa.py` (with host-side resource lifecycle tracking in `scripts/native/docker_lifecycle.py`) and requires Docker with Linux amd64 containers, BuildKit, 14 GiB available build memory and sufficient image/cache storage. The CLI accepts an exact source SHA and dedicated cache, work and output directories outside the repository. Before invocation, run the [mandatory exact-PR baseline and 13-path manifest preflight](../../.ai/tasks/active/pr3-native-toolchain.md#mandatory-preflight-reference); `isolated-qa.py` itself validates `HEAD`, origin and regular blobs, not the outer 13-path digest.

```sh
python -I -B scripts/native/isolated-qa.py \
  --source-sha d2d31365bc97a2cb51c166f6cdf2d0927de32820 \
  --cache ../native-toolchain-cache \
  --work ../native-qa \
  --output ../../outputs/native-qa \
  --accept-android-sdk-license
```

Acquire precisely the archives and catalog named by `scripts/native/toolchain/archives.json` and verify their committed SHA256 values. Android SDK, NDK, command-line tools, CMake and `repository2-3.xml` come from `https://dl.google.com/android/repository/`. The catalog supplies original package revisions, checksums and required license references. Gradle 9.4.1 comes from `https://downloads.gradle.org/distributions/`. Its wrapper JAR comes from Gradle commit `2d6327017519d23b96af35865dc997fcb544fb40`. pnpm 10.34.10 comes from its npm registry tarball, with registry SHA512 integrity checked during initial acquisition. The committed SHA256 inventory is the replay anchor.

`--accept-android-sdk-license` requires the Owner to have accepted the Android SDK License Agreement. The Owner explicitly authorized this local task's acceptance. Image preparation imports the required packages' local metadata and the `android-sdk-license` acceptance from the pinned official catalog. It rejects additional license IDs. No host license store is mounted. The build then sees a fully prepared read-only SDK. Review the [Android SDK License Agreement](https://developer.android.com/studio/terms) before using the flag in another environment.

The Dockerfile pins official Node 24.22.3 and Temurin JDK 17.0.18+8 Linux amd64 manifests. Archives pin pnpm 10.34.10, Android platform 37.0 revision 2, build-tools 37.0.0/36.0.0, NDK 27.1.12297006, CMake 3.22.1, command-line tools build 15859902 and Gradle 9.4.1. The image installation runs without network access. Its context contains only the explicit trusted scripts and reviewed archives. The host's package caches and credentials are excluded.

Each execution records image build metadata, a bounded build log, the admitted source archive and the inspected container policy in its work directory. Its output directory records `lifecycle.json` (execution-scoped resource ownership, cleanup attempts and interruption/journal state), a host-generated `provenance.json`, and on receipt publication failure a separate `receipt-failure.json`. A successful output directory also contains the signed QA APK and `SHA256SUMS`. The receipt binds the source tree/SHA, lock digest, execution image ID (`toolchainImageId == toolchainManifestDigest` under Docker `--load`), execution identity, unsigned and signed APK digests, ephemeral certificate and independent inspection. Note that image context preparation normalizes `\r\n` to `\n`, so LF script hashes in provenance receipts can differ from raw CRLF Windows working-tree hashes (for example, `scripts/native/verify-apk.py`). Failure receipts preserve the observed error. Inspect the actual receipt before claiming a successful build. No automatic retry or publication is performed.

The follow-up `docker_lifecycle.py` integration, fault-injection tests (`docker_lifecycle_test.py`) and opt-in live Docker harness (`live_lifecycle_test.py`) are tracked in [PR3-NATIVE-LIFECYCLE-01](../../.ai/tasks/active/pr3-native-lifecycle.md). The earlier verified local APK (`25ae67dc...`) belongs to the pre-lifecycle `isolated-qa.py` snapshot (`c38220f1...`); live lifecycle acceptance and an end-to-end rebuild with the updated controller remain pending.

The verifier defines native executable locations as `lib/{arm64-v8a,x86_64}/lib*.so` and managed executable entries as `classes.dex`, `classes2.dex` and subsequent DEX files. It rejects ELF/DEX/shebang payloads outside this inventory and additional `.so`, `.dex`, `.exe`, `.dll`, `.jar` or `.apk` paths. This is structural inspection of the defined QA contract. It does not prove semantic application safety or replace Android device startup, install/upgrade and 16 KiB page-size acceptance.
