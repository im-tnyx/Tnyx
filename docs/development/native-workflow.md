# Native workflow integration candidate

Status is an unpublished local integration candidate for [PR3-NATIVE-BUILD-INTEGRATION-01](../../.ai/tasks/active/pr3-native-build-integration.md). Local fixtures, Docker execution and APK evidence are recorded separately from future hosted acceptance. No workflow dispatch, secret update or publication is authorized by this document.

Local integration acceptance is complete. The final frozen executor produced a fresh 460-task Android build, independent APK verification and scoped cleanup. Three independent reviews passed. Actual local synthetic signing and mocked hosted admission/artifact fixtures passed with their scopes explicitly separated. Hosted/default-main/license/capacity/artifact-service/Environment and device acceptance remain unverified.

## Interface and admission

The existing `.github/workflows/mobile-qa-build.yml` is named **TNYX MOBILE BUILD**. Its inputs are `platform=android`, `mode=build`, `source=main|pr`, `signing=ephemeral|persistent-test`, `pr_number` and `expected_sha`. PR source requires a positive PR number and an exact lowercase forty-character expected SHA. Main accepts an optional matching expected SHA and rejects a PR number. Persistent-test signing is main-only. Ephemeral keys do not guarantee upgrades across separate runs.

Server-side job guards reject non-main/non-Owner/rerun/wrong-workflow dispatches before checkout. A separate reject job fails visibly for those invalid dispatches. Trusted Python and Node admission then recheck repository/Owner IDs, actor and triggering actor, workflow path/ref/revision, run ID and first attempt, clean checkout HEAD/origin and current main. Eligible PRs must be open, same-repository, Owner-authored, target exact current main and include it without behind commits. Source is revalidated before execution, artifact export, key admission and final upload binding.

All dispatch inputs enter scripts through environment variables. They are never interpolated into shell command text. GitHub API access uses only the read-only `contents`, `pull-requests` and `actions` permissions. Admission/API child environments exclude signing secrets and Actions command-file channels.

## Source and execution boundary

The trusted executor is checked out at the admitted main workflow revision. A separate fresh bare Git repository contains application source objects fetched at the admitted exact SHA. Raw regular Git blobs construct the source tar. Symlinks, submodules and unsafe archive paths are rejected. No source-controlled helper is executed on the host.

Trusted lifecycle, Dockerfile, archive pins, proxy, native preparation/capture, verifier, signing helpers and workflow controller always come from the trusted checkout. Their raw hashes are bound separately from the application source/archive/lockfile digests. The accepted `isolated-qa.py` handles compilation with UID1000, read-only root/input, disposable bounded work/output, dropped capabilities, no-new-privileges, two CPUs, 14 GiB memory with no additional swap, 1024 PIDs and a 5400-second compile timeout. It uses the execution-owned restricted CONNECT proxy and bounded cleanup. It terminates/removes the builder and proxy before trusted output capture.

Application stdout/stderr is captured to bounded files. It is never streamed to GitHub Actions command parsing. Host console messages are constant trusted status/failure text. Failure does not upload a successful artifact. The old direct-host `build-android.mjs`, `sign-android.mjs` and host-SDK preparation helper remain historical source files and are not called by this candidate workflow.

## Hosted toolchain prerequisites

The candidate targets Linux amd64 `ubuntu-24.04` with Docker Buildx, cgroup v2 and at least two CPUs. Preparation measures actual daemon memory, host `MemAvailable`, workspace free space and Docker data-root free space before archive acquisition/image construction. Build preparation requires roughly 16 GiB total daemon memory, at least 15 GiB currently available host memory and 20 GiB free on both storage locations. Signing-only preparation requires roughly 4 GiB total / 3 GiB available memory and the same disk headroom. An unsuitable host fails visibly without shrinking isolation limits or falling back to direct-runner compilation.

GitHub documents public standard Ubuntu runners with 16 GB memory and 14 GB SSD, while private runners have 8 GB memory. The standard label alone does not guarantee this candidate's measured memory/disk requirements. In particular, its documented disk guarantee is below the 20 GiB preflight threshold. Actual hosted capacity is unverified. If measurements fail, the Owner must separately authorize a supported sufficiently resourced hosted route. No larger runner or external infrastructure is provisioned here. See [GitHub runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).

The non-secret repository variable `ANDROID_SDK_LICENSE_ACCEPTED=android-sdk-license` is required only after the Owner explicitly accepts the SDK agreement for hosted use. Previous local acceptance does not populate or authorize that hosted setting. This task does not create or change the variable. Missing acceptance fails before acquisition/build. Additional license IDs remain rejected.

`archive-urls.json` maps exactly ten reviewed names to official HTTPS URLs. Acquisition is bounded by size/time and verifies existing `archives.json` SHA256 values. No host SDK, package cache or license store is mounted. Node/JDK base digests and offline image installation remain pinned. Separate jobs may rebuild different image bytes from identical reviewed inputs. Build image and signer image identities are therefore separately recorded, with equality of the trusted normalized script/pin map required. Reproducible image or APK output is not claimed.

## Receipts and artifact service binding

Only the trusted host exports the four-file artifact inventory after native verification and cleanup succeed.

- `TNYX-debug.apk`
- `SHA256SUMS`
- `build-info.json`
- `provenance.json`

The receipt binds repository ID, source mode/PR/head/base, trusted workflow revision, executor digest map, source archive/lock digests, build image, run ID/attempt, execution ID, build/signing modes, unsigned and signed APK digests, certificate/inspection and cleanup. Generated checksum/build-info files are verified against that trusted receipt. PR-generated files are not accepted as independent evidence.

Pinned upload-artifact v7 with `archive: true` produces a real artifact ID and compressed archive digest after upload. Trusted job outputs bind those values and the raw provenance receipt hash. A separate API read validates exact artifact ID, digest, expiry, bounded size, repository/head/run origin and the workflow run path/main revision/Owner/attempt. Artifact names are display labels and never authorization.

The artifact service's digest identifies the uploaded ZIP, not the APK or provenance individually. Before protected signing, the authenticated GitHub API returns a signed storage URL. The token is not forwarded to storage. Only HTTPS on the reviewed storage host suffixes is accepted and secondary redirects fail closed. The exact compressed bytes/size are independently checked before extraction. Extraction accepts exactly four bounded regular filenames, rejects duplicate/extra/path-traversal/symlink/special/encrypted entries, then rechecks receipt/APK/checksum/build-info identity. API metadata lacks artifact run-attempt identity, so attempt is independently bound through the current trusted run response, producer outputs and receipt. Live service semantics/permissions remain a hosted acceptance requirement. See [artifact API](https://docs.github.com/en/rest/actions/artifacts) and the [pinned upload action contract](https://github.com/actions/upload-artifact/tree/cf430e030ddbb5b0abf93d22962f4752f3646cd9).

## Signing separation

Ephemeral builds use the accepted separate, network-disabled signer after source execution and capture. The fresh QA key exists only in signer tmpfs. The final verifier uses the trusted host account UID for private bind outputs, including non-1000 Linux runner accounts. The untrusted builder remains UID1000.

Persistent-test uses a separate `mobile-signing` job guarded to main-only source. Keep `MOBILE_SIGNING_ENABLED`, `ANDROID_CERT_SHA256`, `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` and `ANDROID_KEY_PASSWORD` under the existing protected environment contract. Its deployment-branch/reviewer restrictions require Owner verification during hosted activation. This task accesses no real values and does not modify environment controls.

Before key access, trusted artifact bytes/receipt and a credential-free, read-only isolated APK parser must pass. The key-access step independently rechecks current main, artifact identity, executor map, gate and actual APK bytes. Only that step receives key inputs. A temporary private host directory holds the decoded key outside source, mounted read-only only into the trusted network-disabled signer. Parser and signer tools remain an attack surface. The read-only image, no network, dropped capabilities, separate job, narrow mounts, bounded time and independent post-sign verification constrain it. Host administrators, daemon, kernel, toolchain publishers and trusted parsers remain trusted assumptions.

Temporary key material is deleted and signer cleanup is verified before final metadata export. Final provenance preserves the original build receipt and adds a separate signer image, signer receipt/cleanup, certificate and final APK digest. Persistent final consumers use `verify_final_bundle`, not the ephemeral/signing-input interpretation. Intermediate signing inputs retain one day and final artifacts seven days. A failed persistent job has no ephemeral fallback final artifact.

## Failure recovery and activation

Invalid combinations, stale identity, missing license/capacity, parser/signature mismatch, archive/receipt mismatch and incomplete cleanup fail closed. No blind automatic retries are implemented. Preserve execution journals and diagnose an ambiguous local outcome before another run. Cleanup touches only execution-owned resources. SIGKILL, host crashes and journal replay recovery are not established. Allowlisted dependency origins still permit data transfer and retain denial-of-service risks.

The candidate is unpublished. GitHub requires dispatchable workflow content on the default branch, and this contract additionally requires exact current trusted main. Thus hosted acceptance cannot be obtained by dispatching this unpublished PR revision. First complete separately authorized signed publication, exact-head review and the legitimate governance delivery route. Existing required integrity/trusted-validation failures block normal delivery. No Owner approval is treated as executable agent bypass authority. Only after legitimate trusted-main delivery, separate hosted SDK acceptance/configuration and measured capacity should a separately authorized dispatch test artifact-service binding, protected signing and cleanup. See [manual dispatch requirements](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow#defining-inputs-for-manually-triggered-workflows).

The current read-only [protect-main configuration](https://github.com/im-tnyx/Tnyx/rules/29462643) is active on the default branch. It requires strict App5032971 attribution/integrity checks, signed commits, CODEOWNERS review/thread resolution and squash delivery. It has no bypass actors and reports `current_user_can_bypass=never`. This establishes configured controls, not a newly executed merge-enforcement test. Current integrity failure means normal delivery requirements are unmet. A separate authorized governance decision must establish a legitimate delivery route before hosted activation. No existing executable bypass is assumed and no ruleset change or merge attempt is performed here.

No local or static result proves hosted execution, protected Environment enforcement, actual artifact-service behavior, physical 16 KiB Android runtime, install/upgrade, device startup or production readiness.
