# PR3 repository independence cleanup

Status: Independent Review, then Owner Acceptance. Task ID: `PR3-PRE-MERGE-REPOSITORY-INDEPENDENCE-CLEANUP-01`.

Codex `/root` is the implementation writer. Read-only independent reviewers assess the frozen candidate. Baseline is PR #3 HEAD `f463a8f5d1d8eef87333f593e33eeb53985f7110`, main `76942b9b5e68b423799a848771a66af0e8423ebe`. A separate detached worktree preserves earlier workspaces. No new delivery branch or PR is required.

Remove unnecessary cross-project comparisons and private workstation/evidence locations from all tracked files. Original text, reuse provenance and audit inventory are preserved under the external evidence ID matching this task. Evidence IDs in historical briefs refer to that external archive, not repository paths. Copyright, licenses, third-party dependencies and upstream documentation retain their attribution.

Codespaces workflow, scripts and docs now use `TNYX_PREVIEW_CODESPACE` and `TNYX_PREVIEW_CODESPACE_ID`. Before activation, the Owner must provision these two public values in the protected `codespaces-trusted` environment, verify dedicated identity and retain the previous configuration until all trusted callers have transitioned. Follow [activation prerequisites](../../../docs/development/codespaces-live-activation.md). Missing configuration must reject the operation. No external configuration was changed by this task.

Native binaries and previous device/emulator acceptance are preserved. The accepted post-merge sequence remains controlling for physical Android APK, hosted Codespaces, Expo Go, OTA, EAS and Main Card. Apple activation requires membership/protected setup; 16 KiB runtime remains pending a suitable target.

Next action is one Owner-authorized signed non-force publication of the reviewed tree to existing PR #3 after local validation and independent reviews. No source publication, merge, bypass, environment change, Codespace operation or Expo execution is authorized by this cleanup. Verify fresh CI and the new exact revision before any later governance action.
