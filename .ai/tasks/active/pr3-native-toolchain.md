# PR3-NATIVE-TOOLCHAIN-01

Historical local snapshot (`2026-12-23 15:51`). Follow-up execution-scoped Docker lifecycle changes are tracked separately in [pr3-native-lifecycle.md](pr3-native-lifecycle.md).

| Field | Record |
| --- | --- |
| Task / phase | `PR3-NATIVE-TOOLCHAIN-01` / Self-Review complete for 15-file snapshot; independent review pending |
| Repository / PR | `im-tnyx/Tnyx` (`1496080772`), existing Draft PR #3; Project sync `N/A` |
| Branch / baseline | `feat/mobile-preview-and-qa-builds`, `d2d31365bc97a2cb51c166f6cdf2d0927de32820` |
| Base / direct parent | `8d775806d392fbc4d098f3d41c0119fbed423940` / `1976c2f1f2e6cb021f1fe8c1f77878b7ea74594c` |
| Coordinator / ownership | Codex local `/root` (sole snapshot writer); superseded in working tree by [pr3-native-lifecycle.md](pr3-native-lifecycle.md) |
| Last commit agent / SHA | Published baseline `d2d31365bc97a2cb51c166f6cdf2d0927de32820` (`im-tnyx`); snapshot itself uncommitted |
| Starting / local workspace | Clean checkout at start; snapshot ended with 15 uncommitted files (`outputs/native-qa/working-tree-manifest.json`, digest `a6a64b40...`). Current checkout has additional lifecycle files; see [pr3-native-lifecycle.md](pr3-native-lifecycle.md). |
| Owner authority | Local native implementation and proof only, after disclosure of unresolved historical Cloud-file overlap. Unavailable Cloud worktree remains outside this task. |
| Current / previous agent | Codex local `/root` implemented this snapshot. Published preview implementation belongs to the previous Cloud task. |
| Review relationship | Implementer self-review only. Independent Engineering, Security and DevOps reviews pending. |

## Goal and scope

Build a real Android QA APK from the exact admitted committed source (`d2d31365...`). Bind captured bytes, dependency lock, immutable toolchain image, execution identity and an isolated ephemeral certificate in a trusted receipt. Allowed snapshot paths: `scripts/native/isolated-qa.py`, its tests, `scripts/native/toolchain/`, `prepare-android.mjs`, `verify-apk.py`/tests, development docs, this brief and `.ai/current.md`. Workflow integration, Codespace/EAS operations, production config, persistent keys and publication remained outside scope.

## Existing controls and decisions

- The published synthetic isolation proof remains historical evidence. The native runner extends its non-root, read-only, bounded tmpfs and post-termination capture approach for compilation.
- Reuse `prepare-android.mjs` (checksum-checked local wrapper option) and `verify-apk.py` (LOAD congruence, executable inventory, Build Tools 37 versioned signer prefix).
- Build unsigned. Generate and use the ephemeral signing key only after removing the untrusted build container. Independently inspect the signed APK in another credential-free container.
- Pin official Node 24.22.3 and Temurin JDK 17.0.18+8 Linux amd64 manifests. Verify SDK/NDK/CMake/Gradle/pnpm archives against `scripts/native/toolchain/archives.json`. Docker `--load` records `toolchainImageId == toolchainManifestDigest` for both local images.
- Acquire dependencies through a private per-execution network and CONNECT-only public-origin allowlist (including `repo.reactnative.dev`). TLS and lockfile integrity remain required; this does not prove reproducible builds or semantic source-to-binary equivalence.
- Runtime bounds: 10 GiB tmpfs workspace, 512 MiB tmpfs output volume, 14 GiB RAM, 2 CPUs, 1,024 PIDs, 5,400 s timeout, final 256 KiB log retention. Raw Git blobs prevent host EOL conversion.

## Historical preflight reference

The earlier snapshot verified `HEAD`, origin and the 13-path published manifest (`6c996df6ce310fe26e817c9478b467e42f312fa2bb292a07184c112df8dfeeb7`) from `outputs/native-qa/published-manifest.json` using raw Git blobs and SHA256 over sorted-key compact JSON. This applies only to `d2d31365...`. That checkpoint has been superseded by published `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2`. Do not reset to the earlier checkpoint or reuse its manifest for current admission. Follow the [current acceptance brief](pr3-native-lifecycle-acceptance.md) and [build guide](../../../docs/development/mobile-builds.md#local-native-proof). The runner validates current `HEAD`, origin and regular blobs.

## Historical build progression and final snapshot result

All 13 individual hashes in `published-manifest.json` matched raw blobs (`draft-preview.mjs`: `3de6a8e77a2495687dd5533cc12b2fb1d975d33fdeae96c432601605952dffeb`).

- Earlier attempts (historical, all preserved in `outputs/native-qa/`): `42668de0` (Git archive EOL conversion → switched to raw Git blobs); `22de4b00` (read-only Java home → disposable `/work/home`); `2f91e501` (CMake owner-only perms → non-root readable/executable install); `bb761cf7` (missing SDK license/metadata → Owner accepted `android-sdk-license`, official pinned catalog imported); `71a6640d` (Maven redirect → added `repo.reactnative.dev`); `db390a94` (248 tasks, Room SQLite load from non-exec temp → executable `/work/tmp`; earlier run recorded 5 APK and 3 boundary tests in `outputs/native-qa/regression.log`); `097c7ad2` (OOM at 12 GiB → 1 Gradle worker, in-process Kotlin, Ninja `-j1`); `a54dcb12` (456 tasks, 8 GiB workspace full during `stripDebugDebugSymbols` → 10 GiB workspace / 14 GiB RAM).
- Real build `db8e8236c96d4ae58d9fbc8bc305d427` (orchestrator `c38220f1...`): completed `460` Gradle tasks in `33m 49s`, `ExitCode=0`, `OOMKilled=false`; unsigned APK SHA256 `b22a154c42ca8ceb130d6c18c3741407b30bc7496827f4ce82b5af28dce58966`. **Receipt note:** `outputs/native-qa/db8e8236c96d4ae58d9fbc8bc305d427/provenance.json` remains `status: "failed"` because the pre-fix verifier rejected Build Tools 37's versioned signer prefix; its sibling `TNYX-debug.apk` (SHA256 `9a18b6c29ee9b373128818779d9f21a28413961357cac09ab855e4e01f37b4b3`) is preserved failure evidence, not the final verified artifact.
- Final verification `25ae67dc53c346eaa62dd695ed2b777e`: after adding Build Tools 37 signer-prefix support to `verify-apk.py` (LF image hash `02f6aabb...`, raw CRLF working-tree hash `36901382...`), this run re-signed the hash-verified unsigned APK with a new ephemeral RSA-3072 key and passed independent inspection (`status: "verified"`). Only `scripts/native/verify-apk.py` differed between build image `sha256:6b816259dcd6a29f79a9b308992f9df69d5aea0d8b975a16591977a366e15796` and verifier image `sha256:32fbc21b1bc2aa96dd5e79414c56f0ab49bf270429842ca74624d40a8a20a78b`.
- Final verified APK: `142,908,461` bytes, SHA256 `49d9b59b4e773e39131b80e4427336611a88ecf15fce734950e2be93d4da8d49`, `dev.tnyx.preview`, debuggable, backup/OTA disabled, 50 native libraries (`arm64-v8a`, `x86_64`), 21 DEX files, embedded dev JS bundle, certificate `296bd80d97d4e30a95908e5d7cda1ea16f99a76b89e0a6af23fac10bfd304e28`.

## Validation and review (snapshot)

| Check | Result | Evidence / gap |
| --- | --- | --- |
| Published 13-path raw-blob manifest | `PASS` | `outputs/native-qa/published-manifest.json` (`d2d31365...`) |
| App lint, TypeScript, 33 mobile tests | `PASS` | `outputs/native-qa/app-validation.log` (no SHA/timestamp header) |
| 34 preview regressions | `PASS` | `outputs/native-qa/regression.log` (contains earlier 5 APK + 3 boundary tests) |
| 6 APK parser/signer + 4 boundary tests | `PASS` (refreshed in follow-up) | Snapshot report claimed 6/6 and 4/4 without a separate log; fresh logs recorded in `pr3-native-lifecycle.md` |
| Real build + isolated sign/verify | `PASS` | `db8e8236...` (build) + `25ae67dc...` (`verified` receipt); applies to `c38220f1...`, not later `isolated-qa.py` edits |
| Independent Engineering/Security/DevOps review | `PENDING` | Implementer self-review only |
| Published PR #3 App checks | `PASS` / `FAIL` (offline snapshot) | `outputs/native-qa/github-checks.json` (`2026-12-23T10:19:14Z`): attribution `SUCCESS`, integrity `FAILURE`, Draft `BLOCKED` |
| Hosted integration, persistent signing, device & 16 KiB acceptance | `NOT_RUN` | Outside local scope |

## Handoff

This snapshot was reported in `outputs/native-qa/PR3-NATIVE-TOOLCHAIN-01-report.md` (15-file manifest preserved unchanged). Because subsequent uncommitted `docker_lifecycle` edits modified `scripts/native/isolated-qa.py` and added three untracked files, resume from [pr3-native-lifecycle.md](pr3-native-lifecycle.md). Static inspection does not establish physical-device or hosted acceptance; no task record supplies publication or merge authority.
