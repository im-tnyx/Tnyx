# PR3-NATIVE-BUILD-INTEGRATION-01

| Field | Record |
| --- | --- |
| Task ID / assignment ID | `PR3-NATIVE-BUILD-INTEGRATION-01` / local integration candidate |
| Task phase | Verified & Complete for local integration scope; hosted acceptance pending |
| Owner authority / scope | Current explicit task authorizes bounded local native workflow integration, local builds, synthetic signing, regressions and independent Engineering/Security/DevOps reviews. No staging/commit/push/PR mutation/hosted dispatch/merge or real persistent signing access. |
| Observed base / head | Published HEAD `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2`; main `8d775806d392fbc4d098f3d41c0119fbed423940`; branch `feat/mobile-preview-and-qa-builds` |
| Repository / PR | `im-tnyx/Tnyx`, ID `1496080772`, [Open/Draft PR3](https://github.com/im-tnyx/Tnyx/pull/3), 10 commits and 55 published changed paths. Latest published SSH signature GitHub verified `valid`. |
| Context / development / publication / security | Prior acceptance verified and preserved. Current local candidate unpublished. Hosted trusted-main acceptance and normal governance delivery remain separate gates. |
| Local workspace / competing writes | Owner LocalCloud `workspaces/Tnyx`. Codex `/root` sole writer; three separate read-only reviewers. Starting exactly 10 expected uncommitted paths, no staged/deleted paths; original external acceptance evidence preserved. |
| Current / pending work | Local integration, final frozen-runner build, full regressions, live scenarios, synthetic protected-signing and three independent final reviews complete. Candidate remains unpublished. Hosted/default-main/capacity/license/service/Environment and device acceptance remain separate gates. |

## Requirement and expected outcome

Integrate the accepted native executor into the existing Android workflow while keeping trusted main control separate from exact admitted application source. Close the prior final-runner acceptance qualification with one fresh build after relevant executor changes are finished. Produce trusted artifact/run/receipt binding and a safe main-only persistent-test contract without hosted dispatch or real key access.

## Approved scope and acceptance

Allowed paths are the existing native workflow, native executor/control/helper/tests, native operational docs and applicable continuity. Preserve the previous ten-file candidate's fixes and historical receipts. No app feature, Expo/OTA/Codespace workflow consolidation, governance policy or integrity-classifier change is authorized. Build APKs/logs/journals/manifests stay outside the repository. Full behavior and prerequisites are owned by [native-workflow.md](../../../docs/development/native-workflow.md).

## Technical decisions

- Workflow remains `.github/workflows/mobile-qa-build.yml`, named `TNYX MOBILE BUILD`, Android/build only. PR source requires exact expected SHA. Persistent-test is main-only.
- Restore server-side trusted-main/Owner/revision/attempt guards before checkout, with visible rejection for invalid dispatches. Trusted helpers independently revalidate admission.
- Raw application Git blobs come from a separate bare object repository. Trusted helpers/image inputs stay rooted in the independently checked trusted executor checkout.
- Capture untrusted logs to files. No application dependency/config/Gradle execution occurs on the trusted host in this workflow.
- Actual upload ID/digest, API repository/run/workflow origin, producer receipt hash and independently hashed ZIP bytes bind downstream input. Exact bounded regular-file inventory is enforced.
- Pre-secret parsing is isolated. Synthetic/persistent signing use separate trusted network-disabled containers; non-1000 host UID is retained for private output verification. Original build image and separately rebuilt signer image remain distinct identities with matching reviewed input hashes.
- Hosted preparation measures actual memory/disk and requires explicit hosted SDK license acceptance. Standard public runner's documented 14 GB disk guarantee is below the candidate's 20 GiB free-space preflight. Missing capacity/license fails visibly with no direct-runner fallback. No hosted capacity or variable configuration is claimed.
- Runtime executor freeze SHA256 `996f75200b71c37d7dc9761cd941fa4dbb2a282ccd25cb55c666b4e0087808fe`. Full workflow/helper/input hash map and exact bytes are saved in external `executor-freeze.json` and `frozen-executor/`. No runtime change after freeze is permitted without invalidating the final-build association and repeating affected acceptance.

## Current checkpoint and agent contributions

| Agent / session | Actual contribution | State | Commit / evidence |
| --- | --- | --- | --- |
| Prior Cloud/local implementers and Antigravity | Published native/preview implementation and earlier reconciliation | Historical | `cf9d8c3` and earlier briefs |
| Codex `/root` | Prior accepted ten-file candidate, current integration and execution | Local scope complete | Uncommitted cumulative candidate |
| `engineering_review` | Independent baseline/candidate reviews and final actual artifact/source/cleanup readback | PASS | Direct-host execution, expected SHA, pre-checkout guards and UID/help findings resolved |
| `security_review` | Independent source/artifact/signing review and actual final/synthetic APK archive/ELF checks | PASS | Verified final receipts/hashes; hosted mocks and real local execution kept distinct |
| `devops_review` | Independent runner/action/toolchain/candidate review and final execution/evidence readback | PASS | UID and image-equality findings resolved; actual build and resource records verified |

## Validation and review

| Check | Result | Scope / evidence |
| --- | --- | --- |
| Starting ten-file manifest | PASS | `72a0e7ad1ff2c63dc3372936d99f425ed143ad101d4cfe152977a11e4381e2ac`, all raw hashes verified; snapshot preserved |
| Prior acceptance readback | PASS | Actual APK/source/executor/receipt hashes verified. Prior limitation retained as historical. |
| Current offline Python | PASS | 59 native/lifecycle/boundary/contract/verifier tests; mocked hosted context/API/service metadata |
| Native JS admission | PASS | 3 tests covering exact SHA, workflow identity, invalid modes/actors/PRs and races |
| Independent reviews | PASS | Three read-only non-implementing reviewers; code plus actual final APK/source/cleanup and fixture readbacks complete |
| Linux UID1001 probe | PASS | Real synthetic `0600` file read by matching UID, rejected for UID1000; scoped cleanup verified. First Docker-listing timeout preserved separately. |
| actionlint | PASS | Pinned 1.7.12, current seven workflows; optional ShellCheck/pyflakes unavailable |
| Full Linux regression | PASS | Fresh pinned install, native59, JS admission3, mobile33, preview/provenance34, attribution519, security33, governance8, ESLint/TypeScript/Prettier, seven YAML workflows and Python syntax. Initial raw-CRLF replay failed; LF-equivalent external fixture passed with raw workspace unchanged. ShellCheck unavailable. |
| Fresh final executor APK | PASS | Separate immutable bare source, final frozen runner; 460/460 tasks, BUILD SUCCESSFUL in 34m 34s, exit0/OOMKilled=false. Prior executor qualification closed by actual full fresh execution. |
| Live lifecycle | PASS | Five fresh real Docker scenarios with independent absence and synthetic sentinel preservation |
| Synthetic protected signing | PASS | Real local key generation, isolated pre-secret inspection, signer, final verification and cleanup. Hosted context/API/service/download/image preparation explicitly mocked. No real persistent keys accessed. |
| Build/export/bind contract fixture | PASS | Actual trusted controller export/binding, mocked admission/API/upload and child execution, using the separate fresh APK as fixture input. No hosted run claimed. |
| Final independent APK verification | PASS | Application/version metadata, hardened archive/ELF verification, apksigner and zipalign; all trusted tool commands exit0 |
| Resource/key cleanup | PASS | 20 receipts, 46 created/observed resources plus one pre-create listed name independently absent; no matching key files in scoped evidence trees |
| Hosted/device acceptance | NOT_RUN | Explicitly outside this task |

Evidence belongs in external Owner storage `evidence/Tnyx/PR3-NATIVE-BUILD-INTEGRATION-01/20261226-local/`. Starting candidate and earlier receipts are preserved. `FINAL-REPORT.md`, `updated-working-tree-manifest.json` and `final-path-hashes.json` provide final cumulative raw-file hashes and outer digest. No tracked deletions or staged paths.

Fresh native execution is `1ee2ef96e8ca41418ec97e20cb21940d`. APK size is 142,908,461 bytes and SHA256 `186f6eb4cfb9a30b4df1adbee54a602e5d44473f4cc785f5560a223fc5ba5e29`. Certificate SHA256 `fea9e345085a5d467614b32219dacedca7d9bc078d5f58ae4997e9859a2224e8`. Image is `sha256:f133e05a1b2ff337cba5a046cd37e2022272ff4de4fd7d11227ed5ed1566f1bf`. All twenty frozen workflow/helper/input hashes remained unchanged throughout and after the build.

The local synthetic persistent-test fixture separately produced APK SHA256 `7729b9e0a9f28b34fd6b4d239b1ad670409e837429bbae418bb38cbb21bdb6d6` and disposable certificate `a36d3f49265570af831a00f8845e92fd1d8241d9fc35825db2f4e91cfcd6d698`. Its mocked IDs/context are fixture data, never real hosted provenance. No protected Environment enforcement or actual artifact-service operation is claimed.

Local final verdict is `LOCAL NATIVE WORKFLOW INTEGRATION PASS — HOSTED ACCEPTANCE PENDING`. Actual hosted use is blocked until legitimate trusted-main delivery, explicit hosted SDK acceptance and measured sufficient capacity. Standard runner labels do not satisfy those gates by themselves. Required App5032971 attribution is SUCCESS and integrity is FAILURE on published `cf9d8c3`; trusted validation also remains failed. Normal delivery is blocked and no bypass authority is inferred.

Read-only ruleset29462643 confirms active default-branch protection, strict App5032971 required checks, signatures, CODEOWNERS/thread resolution and squash. `bypass_actors=[]` and `current_user_can_bypass=never`. No settings mutation or merge attempt tested enforcement. Owner approval alone does not create a bypass route. Separately authorized signed publication/governance resolution must precede any hosted activation.

## Handoff

Preserve the entire reviewed unpublished candidate and external evidence for separately authorized signed publication and hosted acceptance. Local acceptance is complete. The previous final-runner qualification is closed for this new execution, while original records remain historical. Next delivery requires exact-head review and legitimate governance resolution. Trusted-main-only hosted acceptance follows legitimate main delivery, explicit hosted license/configuration and measured runner capability. Do not weaken admission or dispatch from this unpublished PR to test the candidate.
