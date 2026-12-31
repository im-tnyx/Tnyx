# PR3-NATIVE-LIFECYCLE-01 — Execution-scoped Docker lifecycle & reconciliation

This record preserves the earlier local reconciliation. Its candidate was subsequently published as `cf9d8c335e1f5df81d2fe1740e2f21b0093ef9d2`. The earlier uncommitted-work inventory below is historical. Current local acceptance, ownership, SDK permission and live/APK evidence are tracked in [PR3-NATIVE-LIFECYCLE-ACCEPTANCE-01](pr3-native-lifecycle-acceptance.md). Do not reconstruct the earlier scratch checkout or reset to `d2d3136`.

| Field | Record |
| --- | --- |
| Task ID / assignment ID | `PR3-NATIVE-LIFECYCLE-01` / follow-up local reconciliation |
| Task phase | Self-Review pending (offline unit tests + doc reconciliation only; live Docker acceptance and independent review pending) |
| Planning agent | Codex local session (pre-task snapshot `2f7cb765b29742ab89f87339f2c6a8f3`, 2026-12-23) |
| Current implementation agent | Antigravity read-only review + Owner-authorized reconciliation fix (2026-12-24); sole current writer |
| Coordinator | Same writer for local continuity docs; Owner retains delivery/merge authority |
| Previous implementation agent | Codex local `/root` (`PR3-NATIVE-TOOLCHAIN-01` verified snapshot; subsequent uncommitted `docker_lifecycle` files at 21:55–21:59 on 2026-12-23) |
| Last commit agent / SHA | Published baseline `d2d31365bc97a2cb51c166f6cdf2d0927de32820` (`im-tnyx` verified GitHub commit); local work uncommitted |
| Review agent | Implementer/reconciler self-review only; independent Engineering, Security and DevOps reviews PENDING |
| Ownership state | Active local uncommitted worktree (`feat/mobile-preview-and-qa-builds`); no competing writer observed locally; prior Cloud worktree UNAVAILABLE |
| Owner authority / scope | User authorized bounded local fix plan (`go`): fix `isolated-qa.py` capture `inspector` indentation bug + regression test, reconcile task briefs/docs, rerun offline unit tests and write fresh reconciliation evidence outside the repo. No commit, push, merge, workflow/guard edit, or live Docker daemon run. |
| Existing PR / Issue / Project | Existing Draft [PR #3](https://github.com/im-tnyx/Tnyx/pull/3); no Issue/Project assigned; Project sync `N/A` |
| Observed base / head | Base `8d775806d392fbc4d098f3d41c0119fbed423940`, HEAD `d2d31365bc97a2cb51c166f6cdf2d0927de32820`, tree `34ebdf5379c2f63bcd39dbf133b3a4d7445b48e5` |
| Context / development / publication / security | Context reconciled; local code/docs updated; publication unauthorized; required App `5032971` integrity check FAILURE on published baseline (offline snapshot `2026-12-23T10:19:14Z`) |
| Current / pending work | Complete locally: `docker_lifecycle.py`, fault-injection tests, live test harness, `isolated-qa.py` lifecycle wiring + `inspector` indentation fix, docs/brief reconciliation. Pending: independent review, `live_lifecycle_test.py` daemon run, end-to-end modified `isolated-qa.py` build rerun, hosted integration, persistent signing, device acceptance. |
| Next action | Run independent review on the 19-file uncommitted diff; obtain separate Owner authorization before running `live_lifecycle_test.py`, rebuilding end-to-end, or publishing. |
| Local workspace / competing writes | `work/Tnyx` checkout on `feat/mobile-preview-and-qa-builds`; 6 modified tracked + 13 untracked files (including this brief), 0 staged, 0 deleted. Pre-task snapshot preserved in `outputs/native-lifecycle/2f7cb765b29742ab89f87339f2c6a8f3/`. |

## Requirement and separation from PR3-NATIVE-TOOLCHAIN-01

After `PR3-NATIVE-TOOLCHAIN-01` recorded its 15-file verified snapshot (`2026-12-23 15:51`), a follow-up local task snapshotted `pre-task-working-tree-manifest.json` (`16:09:42`) and added execution-scoped Docker ownership/teardown/journaling (`21:55–21:59`) without updating docs, briefs, or manifests. A read-only review (`2026-12-24`) also found an `IndentationError` inside the inline `inspector` script in `scripts/native/isolated-qa.py`.

This brief preserves `PR3-NATIVE-TOOLCHAIN-01` (build `db8e8236c96d4ae58d9fbc8bc305d427`, independent verification `25ae67dc53c346eaa62dd695ed2b777e`) as its own completed historical local snapshot, and tracks the follow-up lifecycle work separately so completed and pending evidence are never conflated.

## Scoped paths

Follow-up paths added or modified after the 15-file snapshot:
- `scripts/native/docker_lifecycle.py` (host-side execution-scoped ownership, write-ahead `lifecycle.json`, bounded teardown, atomic receipt publication, signal deferral)
- `scripts/native/docker_lifecycle_test.py` (offline fault-injection tests; not live daemon evidence)
- `scripts/native/live_lifecycle_test.py` (explicit opt-in synthetic Docker acceptance harness; NOT RUN in this reconciliation)
- `scripts/native/isolated-qa.py` (wired to `Lifecycle`, plus `inspector` indentation bug fix)
- `scripts/native/isolated_qa_test.py` (adds AST regression check for `inspector` inside `with` block)
- `.ai/current.md`, `.ai/tasks/active/pr3-native-toolchain.md`, `.ai/tasks/active/pr3-native-lifecycle.md`, `docs/development/mobile-builds.md`, `docs/development/pr-execution-security.md`

Excluded from scope: `.github/workflows/**`, attribution guard, `README.md`, older historical briefs (`phase-0`, `phase-1`, `mobile-preview-and-qa-builds`), git staging/commit/push/merge, persistent signing, and overwriting historical receipts in `outputs/native-qa/`.

## Evidence and historical receipt preservation

- Preserved unmodified: `outputs/native-qa/` (including `published-manifest.json`, `working-tree-manifest.json`, `PR3-NATIVE-TOOLCHAIN-01-report.md`, `db8e8236...`, `25ae67dc...`, `regression.log`, `app-validation.log`, `github-checks.json`) and `outputs/native-lifecycle/2f7cb765b29742ab89f87339f2c6a8f3/original-evidence-ledger.json` + `pre-task-*.json`.
- Note on `outputs/native-qa/db8e8236c96d4ae58d9fbc8bc305d427/TNYX-debug.apk`: read-only check found `142,908,461` bytes, SHA256 `9a18b6c29ee9b373128818779d9f21a28413961357cac09ab855e4e01f37b4b3`, distinct from the verified artifact in `25ae67dc53c346eaa62dd695ed2b777e/TNYX-debug.apk` (`49d9b59b4e773e39131b80e4427336611a88ecf15fce734950e2be93d4da8d49`). It comes from the failed-verification run (`status: "failed"`) and is preserved only as historical failure evidence, not the final verified APK.
- Reconciled 19-file manifest, fresh offline unit-test logs (with revision/timestamp headers), and reconciliation report are written under `outputs/native-lifecycle/2f7cb765b29742ab89f87339f2c6a8f3/` outside the repository.

## Validation and gates

| Check | Status | Scope / note |
| --- | --- | --- |
| `verify_apk_test.py` (6 tests) | `PASS` (6/6, Windows Python) | Fresh log: `outputs/native-lifecycle/2f7cb765b29742ab89f87339f2c6a8f3/reconciliation-tests.log` |
| `isolated_qa_test.py` (5 tests) | `PASS` (5/5, Windows Python) | Includes new `inspector` AST regression; fresh log above |
| `docker_lifecycle_test.py` (24 tests) | `PASS` (24/24, Windows Python) | Offline fault-injection tests only; not live daemon evidence |
| `live_lifecycle_test.py` | `NOT_RUN` (AST `OK`) | Requires live Docker daemon access and separate Owner run authorization |
| `git diff --check` & relative Markdown links/anchors | `PASS` | `0` whitespace errors, `0` broken links/anchors across all 5 touched docs |
| Historical receipt preservation (`outputs/native-qa/`) | `PASS` (21/21 unchanged) | Verified byte-for-byte against `original-evidence-ledger.json` |
| Full `isolated-qa.py` end-to-end native rebuild | `NOT_RUN` | Modified `isolated-qa.py` has not been rerun through a 33-min native build; prior APK proof belongs to `c38220f1...` |
| Independent Engineering / Security / DevOps review | `PENDING` | Self-review only |
| Published PR #3 checks (`d2d31365...`) | `UNAVAILABLE (live)` / offline snapshot `2026-12-23T10:19:14Z` | Attribution `SUCCESS`, integrity `FAILURE` (`156918838854`), Draft `BLOCKED` |
| Hosted workflow integration, persistent signing, device & 16 KiB acceptance | `NOT_RUN` | Outside local scope |

## Handoff

Do not treat the earlier `PR3-NATIVE-TOOLCHAIN-01` APK receipt as end-to-end proof for the modified `isolated-qa.py` lifecycle controller. Before publication or hosted integration, obtain independent code review of the complete uncommitted diff, authorize and execute `live_lifecycle_test.py` (and end-to-end `isolated-qa.py` verification if required), and resolve the PR #3 integrity gate through Owner-controlled delivery rules.
