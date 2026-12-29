# PR3-NATIVE-LIFECYCLE-ACCEPTANCE-01

This is the completed prior acceptance record. The later unpublished workflow/source/artifact integration and fresh final-executor proof are tracked in [PR3-NATIVE-BUILD-INTEGRATION-01](pr3-native-build-integration.md). Its runtime changes were not part of the earlier APK or manifest below. Original external evidence remains preserved.

| Field | Record |
| --- | --- |
| Task ID / assignment ID | `PR3-NATIVE-LIFECYCLE-ACCEPTANCE-01` / LocalCloud acceptance |
| Task phase | Verified & Complete for local scope; hosted integration and device acceptance pending |
| Owner authority / scope | Explicit current request authorizes bounded local corrections, live synthetic Docker acceptance, credential-free APK build, disposable QA signing and independent Engineering/Security/DevOps reviews. Owner separately accepted Android SDK license for this local build. No staging, commit, push, PR mutation, hosted dispatch, bypass or merge. |
| Observed base / head | Main `8d775806d392fbc4d098f3d41c0119fbed423940`; admitted PR HEAD `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2`, parent `d2d31365bc97a2cb51c166f6cdf2d0927de32820` |
| Repository / PR | `im-tnyx/Tnyx`, ID `1496080772`, [Draft PR #3](https://github.com/im-tnyx/Tnyx/pull/3), 10 commits / 55 paths at admission; GitHub commit signature verified `valid` |
| Context / development / publication / security | Current baseline reconciled. Local acceptance authorized. Publication prohibited. Historical receipts remain historical. Hosted checks and device acceptance remain separate. |
| Local workspace / competing writes | `workspaces/Tnyx` under Owner LocalCloud root. Starting worktree clean, 115 tracked files, no staged/deleted/untracked work. Codex `/root` is sole writer for this task. Independent reviewers are read-only. |
| Current / pending work | Baseline, archive admission, offline/full regressions, five live synthetic cases, fresh APK build, separate signing, independent APK inspection and three independent reviews complete. All 51 recorded ephemeral resources independently absent. No publication performed. Hosted integration and device acceptance remain separate. |

## Requirement and expected outcome

Establish actual local lifecycle and fresh APK evidence for the current published implementation. Use the exact committed PR source and independently identified trusted executor. Preserve earlier toolchain proof without treating it as current acceptance. Keep the reviewed state available for `PR3-NATIVE-BUILD-INTEGRATION-01`.

## Approved scope and acceptance

Allowed changes are native runner/harness regressions and applicable task/build documentation. Preserve application, workflows, release guards, governance policies, attribution classifier and hosted behavior. APKs, logs, journals, synthetic key material and manifests stay outside Git. A successful receipt requires verified artifact inspection and complete scoped cleanup. Physical-device and hosted acceptance remain pending.

## Technical decisions

- Restore only the resolved trusted script directory for Python `-I` sibling imports.
- Validate an explicit builder environment-name allowlist, exact source/output mount identities, image/network, CPU/swap/DNS and tmpfs policy.
- Extend the existing live harness with actual successful workload exit, trusted marker capture/hash, exit 17, quota/rootfs/synthetic credential/network probes and background-child containment. Retain timeout/SIGINT/SIGTERM cases.
- Keep collision, replacement identity, ambiguous daemon outcomes and exhausted cleanup as controlled offline faults. No journal replay, SIGKILL or host-crash recovery claim.
- Ten reviewed archive checksums verified before copying into LocalCloud storage. Host Node is `24.17.0`; native execution uses pinned image Node `24.22.3`.
- Build execution `86f7d181cff14d0b8f896150638c448d` started with executor SHA256 `969cc102fbba936befb85587683314d79db4c3114beaeac90205fb91f13338d8`. While it compiled, final validator added stricter mount-count/tmpfs assertions. Creation commands did not change. Final validator SHA256 `af65a9401b5abd0e41d25591d02289f7c6c71064471c61fa006ae56df871e73c` passed against the actual saved container inspection. Both exact executor files are preserved outside Git. This readback is distinct from rerunning the complete final entrypoint.

## Current checkpoint and agent contributions

| Agent / session | Actual contribution | State | Commit / evidence |
| --- | --- | --- | --- |
| Previous Cloud/local implementers and Antigravity | Published existing toolchain/lifecycle implementation and prior reconciliation | Historical | Published `cf9d8c3`; earlier briefs retain attribution |
| Codex `/root` | Current baseline, evidence capture, scoped import/policy/harness corrections and acceptance execution | Local acceptance complete | Uncommitted working tree |
| `engineering_review` | Independent baseline/delta review and final artifact/cleanup readback | PASS | Import, exit17 and origin-test findings resolved; actual APK and source hashes checked |
| `security_review` | Independent baseline/delta review and final artifact/cleanup readback | PASS | Policy/probe findings resolved; actual APK archive/ELF inspection and receipt hashes checked |
| `devops_review` | Independent baseline/delta review and final artifact/cleanup readback | PASS | Stale instructions resolved; fresh build, tool results and receipt/cleanup evidence checked |

## Validation and review

| Check | Result | Exact revision / environment | Evidence / gap |
| --- | --- | --- | --- |
| Starting manifest | PASS | Admitted `cf9d8c3`, clean Windows checkout | Empty changed-path map digest `44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a`; full 115-file inventory preserved |
| Raw Git source snapshot | PASS | Exact committed source | Archive `8de360b6e837a1e956778722db71f7cea0ae42cc4fb2807007618a4d9b6e9866`; lock `152bbe77e9e8a4e74b7daba573d3e1a880cb4f18e9d9a3fea3bb0bf877b4c11b` |
| Pinned archives | PASS | 10/10 SHA256 values | `archive-verification.json` |
| Offline native regressions | PASS | Python 3.13.14, current local candidate | 26 lifecycle + 8 boundary/proxy/source + 6 APK = 40 tests; inspector AST regression retained |
| Expanded live synthetic acceptance | PASS | Docker 29.10.2, Linux amd64 | Five scenarios, independent resource absence and unrelated synthetic sentinel preservation |
| Governance regressions | PASS | Baseline committed documents | 8 self-tests; 21 committed-document check. Working-tree link validation separate. |
| Fresh native APK | PASS | Exact source, separately hashed executor | 460/460 Gradle tasks executed, BUILD SUCCESSFUL in 34m 56s; exit0, OOMKilled=false |
| Full mobile/security validation | PASS | Separate bounded container, same admitted source and pinned image | 33 mobile, 34 preview/provenance, 519 attribution, 33 security, 8 governance tests; frozen install, ESLint/TypeScript/Prettier, 7 YAML workflows and actionlint1.7.12 core checks. Optional shellcheck/pyflakes unavailable. |
| Independent final APK inspection | PASS | Separate network-disabled trusted inspector | apkanalyzer app/version metadata, apksigner v2/v3 single signer, zipalign and hardened archive/ELF verifier all passed |
| Final cleanup/readback | PASS | 21 receipts / 51 distinct ephemeral resources | Independent daemon absence checks; task-only image alias removed while retaining pre-existing image/cache |
| Independent review | PASS | Three non-implementing reviewers | Engineering, Security and DevOps code and final artifact/cleanup acceptance readback complete |
| Device / hosted acceptance | NOT_RUN | Outside authorized scope | No install, physical 16 KiB acceptance or hosted provenance claimed |

Evidence is in the Owner's external LocalCloud storage under `evidence/Tnyx/PR3-NATIVE-LIFECYCLE-ACCEPTANCE-01/20261226-local/`. Machine-specific absolute paths are recorded only in external receipts. `FINAL-REPORT.md`, `updated-working-tree-manifest.json` and `final-path-hashes.json` provide the full handoff and canonical raw-file digest map. No tracked deletions or staged changes.

Final APK is 142,908,461 bytes, SHA256 `30032a998e530c29a6126bb0bb5a126802a5632e7269ca441aa4d10acf09ae47`. Certificate SHA256 `cc0a614828fb99b4e0f4019fd5eb7b2b4be54b4da2f5c1a6f883c2780e0b9d85`. Verified application ID `dev.tnyx.preview`, versionCode1/versionName0.0.0, debuggable, embedded development JS, backup/OTA disabled, 50 native libraries across both required ABIs and 21 DEX files. Static ELF/ZIP 16 KiB checks passed. Physical device acceptance remains untested.

The fresh unsigned APK digest matches the earlier historical build, but current raw Git input, fresh tmpfs mounts, 460 executed tasks and actual execution timestamps establish this fresh build. No old APK input was mounted. Reproducible/hermetic builds are not established by that match.

The actual-topology live proxy probe passed allowed-registry TLS GET and method/destination/port rejection, with tested direct egress/DNS denied. Allowed-origin data transfer and connection exhaustion remain residual risks. Read-only tool scripts inside the image are intentionally visible; trusted live host scripts and receipt directories are not mounted. Known-key-suffix scans cover only native work/output trees, and private-PEM-header scans cover task-local log/JSON evidence. No exhaustive host secret scan or secure memory erasure is claimed. The synthetic key's only reviewed path is signer tmpfs, and signer removal is verified.

Final remote readback still matches `cf9d8c3`, main `8d77580`, Open/Draft PR3, 10 commits/55 paths. Hosted `Attribution guard integrity` and `Attribution / trusted validation` failures remain outside this task. Final local verdict is `LOCAL NATIVE LIFECYCLE AND APK ACCEPTANCE PASS — HOSTED INTEGRATION PENDING`.

## Handoff

Do not stage or publish this candidate. Local acceptance and independent readback are complete with the executed-snapshot/final-validator qualification above. Preserve the entire uncommitted reviewed state and external evidence for separately authorized `PR3-NATIVE-BUILD-INTEGRATION-01`. Hosted follow-up must address mandatory PR expected SHA, isolated executor integration, artifact/run binding and protected persistent-test signing. No local result activates hosted PR execution.
