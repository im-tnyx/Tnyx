# Codespaces Live: protected delivery and activation

Use this runbook after protected delivery with separate Owner authorization for hosted execution. The post-PR #5 credential-free proof applies to its exact installed control revision. On a later main revision, keep Live disabled and reconcile the existing protected installation, ledger and signed provenance before any new activation. Never overwrite protected state or reuse an old proof as current acceptance. Physical Expo Go testing remains separate.

## 1. Verify the landed control plane

Before any operation on the delivered workflow, including Stop and emergency Stop, configure protected environment `codespaces-trusted` variables `TNYX_PREVIEW_CODESPACE` and `TNYX_PREVIEW_CODESPACE_ID` from the independently verified dedicated Codespace name and immutable numeric ID. These are public identity pins. Provision the new names before delivery if an existing session could require Stop. Retain existing variable configuration until old trusted callers and in-flight operations have been retired; separately verify the new names on the legitimately delivered main workflow before removing obsolete entries. Keep Live disabled during the transition. Missing or incorrect pins fail admission. This procedure does not change environment settings automatically.

Use only `im-tnyx/Tnyx` (1496080772), dedicated preview `orange-guide-69j74gg74vjpf5r9v` (55382543), Owner271889561. Exclude the editing Codespace. Record its initial state, immutable identity, installed versions, Docker capability, root/sudo access and protected-storage ownership. No arbitrary PR script receives root. Keep the existing editing workspace untouched.

On an external authenticated operator, read current main and the applicable landed revision, GitHub verified signature and tree. In a fresh root-owned checkout of that exact landed main, verify HEAD, origin/main and the signature using a separately provisioned public signer trust file. Keep checkout and `.git` root-owned0700, with no replaceable ancestor. The installer accepts SSH allowed-signers or an OpenPGP keyring; use the actual landed commit's signature format and independently established signer. Do not invent a signer, disable verification or install an unmerged candidate. The repository is currently public; credential-free source preparation fails closed if anonymous source access later becomes unavailable.

## 2. Build the standard pinned tool images

For the first installation, build the two tool images from the Dockerfile **Git blob in the verified landed commit**. The deployment CLI's image rebuild commands require an existing protected installation and its receipt. Run the following in a clean root shell after step 1, with the fixed local Docker socket. Keep the resulting public IDs and recipe digest for step 3.

```sh
set -eu
umask 077
proof_dir=$(mktemp -d /root/tnyx-image-receipt.XXXXXXXX)
recipe_path=scripts/codespaces/live-control.Dockerfile
recipe_blob=$(git --no-replace-objects -C "$VERIFIED_MAIN_CHECKOUT" rev-parse "$VERIFIED_MAIN_TREE:$recipe_path")
git --no-replace-objects -C "$VERIFIED_MAIN_CHECKOUT" cat-file blob "$VERIFIED_MAIN_SHA:$recipe_path" > "$proof_dir/Dockerfile"
test "$(git hash-object "$proof_dir/Dockerfile")" = "$recipe_blob"
sha256sum "$proof_dir/Dockerfile"
for target in control worker; do
  docker --host unix:///var/run/docker.sock build --pull --target "$target" \
    --build-arg 'PYTHON_IMAGE=python@sha256:c755b9da2bbf247d2ee0b9ea65436657f28b6e16fe086a8f5a3db99eea1d46de' \
    --build-arg 'DOCKER_CLI_IMAGE=docker@sha256:2bccc79fc5fed23d876bf244fa5fbe78c54bf6b6145a9483604306fd797237d5' \
    --build-arg 'NODE_IMAGE=node:24.22.3-bookworm@sha256:2f6533894e81c654764273b03a065aa3265fa50db292ba8348b6c4bb77233e98' \
    --iidfile "$proof_dir/$target.id" - < "$proof_dir/Dockerfile"
  image_id=$(cat "$proof_dir/$target.id")
  test "$(docker --host unix:///var/run/docker.sock image inspect --format '{{.Id}}' "$image_id")" = "$image_id"
done
```

Record the returned immutable local image IDs, Dockerfile hash and inspected image/container identity. Worker image preparation pins Node24.22.3 and pnpm10.34.10 in a shared readable Corepack cache; runtime Corepack downloads are disabled. Confirm actual versions with network disabled and UID1000. Revalidate platform support before changing a pin; never silently substitute images. Create one named preview-only Docker bridge network, record its identity, and use its name consistently. No public port is published.

## 3. Install disabled protected configuration

Use `/var/lib/tnyx-control` for the host installation and its read-only mount at the same path inside the watchdog container. Check `/`, `/var` and `/var/lib` with `stat` and `findmnt` before creating the installation root. Verify root ownership, safe ancestor modes, real directories and the expected filesystem. Stop if an ancestor is replaceable, the mount is unexpected, or an existing release or ledger requires reconciliation. Leave managed `/opt` permissions intact.

Create root-owned mode 0700 directories `/var/lib/tnyx-control`, `/var/lib/tnyx-owner-authority`, `/var/lib/tnyx-live-state` and `/var/lib/tnyx-preview-homes` for a fresh installation. Use an empty installation root and preserve any existing ledger. Provision the verified public signer trust file as root-owned mode 0600.

Verify a separate Owner maintenance login before applying restricted workflow SSH access. The workflow sudo rule allows the literal command `/usr/bin/python3 -I -S -B /var/lib/tnyx-control/trusted_launcher.py /var/lib/tnyx-control /var/lib/tnyx-owner-authority` followed by one exact operation, `transport-prepare`, `transport-proof`, `transport-live`, `transport-refresh` or `transport-stop`. Verify the installed launcher before switching the workflow account to this allowlist. Confirm a fresh workflow login has no Docker group or direct socket access and denies generic sudo commands. Confirm the independent Owner maintenance and external Shutdown paths still work.

Create a root-owned0600 initial runtime JSON **outside the empty install root** with the following fields. Use actual verified values, not example hashes or invented source receipts:

| Field                              | Source/value                                                                                                |
| ---------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| repositoryId/codespaceId/workspace | 1496080772 /55382543 / dedicated name above                                                                 |
| controlSha/base/head               | Exact verified landed current-main SHA for initial setup                                                    |
| pr                                 | 3 for immediate landed-PR3 acceptance                                                                       |
| workflowId                         | Actual GitHub ID of `.github/workflows/expo-pr-preview.yml`                                                 |
| liveEnabled/hostedAcceptance       | Both boolean `false`                                                                                        |
| controlImage/workerImage           | Actual image IDs from step2                                                                                 |
| identity                           | `{owner,slug,projectId}` from repository variables EXPO_OWNER, EXPO_SLUG, EAS_PROJECT_ID                    |
| toolchain                          | Actual inspected Node/pnpm/image versions and pins                                                          |
| stateDirectory/authHomeParent      | Protected state/home directories above                                                                      |
| expoAuthTemplate                   | Planned root-owned0600 Expo account-state path, not yet populated                                           |
| source/dependencies/archive        | Absolute initial preparation paths; dependencies outside source                                             |
| archiveSha256                      | SHA256 of an actual archive of the verified main revision                                                   |
| network                            | Dedicated named bridge network                                                                              |
| dependencyMounts                   | Nonempty map of `/workspace/node_modules` and applicable workspace node_modules to paths under dependencies |
| workerProfile                      | Exactly `{image:workerImage,network,source,dependencies,authHomeParent,mounts:dependencyMounts}`            |

The initial source/dependency paths are inert assembly configuration until authenticated `codespaces_prepare` replaces them. They are **not** a prepared-package receipt or acceptance. For the initial archive, force `.git/info/attributes` to disable export-ignore/export-subst and use `git archive --worktree-attributes` on the verified SHA; calculate its real digest. Do not use zero hashes or fabricated artifacts. No Expo account state is needed for installation or synthetic proof.

```sh
python3 -B "$VERIFIED_MAIN_CHECKOUT/scripts/codespaces/live_deployment.py" install --source "$VERIFIED_MAIN_CHECKOUT" \
  --root /var/lib/tnyx-control --main-sha "$VERIFIED_MAIN_SHA" --tree "$VERIFIED_MAIN_TREE" \
  --config /root/tnyx-runtime.json --signature-format "$ACTUAL_SIGNATURE_FORMAT" \
  --trust-file /root/tnyx-public-signer-trust --initialize-ledger
cmp "$proof_dir/Dockerfile" /var/lib/tnyx-control/live-control.Dockerfile
```

`--initialize-ledger` is only for a new empty state directory. The CLI installs exact Git blobs and launcher, hashes the executable closure, binds runtime/control/deployment installation digests and keeps Live disabled. The new `transport-*` ingress authenticates the exact Owner Actions run and immutable request artifact; it does not reuse or fabricate the legacy distinct-human authorization record. Legacy v1 remains strict. AI review sessions are advisory evidence only.

## 4. Run the separately approved credential-free hosted proof

Set `CODESPACES_TRUSTED_DELIVERED=true` only after verified installation. Keep `CODESPACES_LIVE_ENABLED` absent/false. Protected `codespaces-trusted` configuration contains the existing operator CODESPACES_TOKEN and exact TNYX_PREVIEW_CODESPACE/name and ID. Do not expose it to workers. No settings are changed by this runbook automatically.

With the already-running verified target and a maximum20minute Owner approval, dispatch **TNYX EXPO PREVIEW / codespaces_proof** from current main. It does not wake a Codespace. It authenticates the run/Owner/artifact and consumes the request once. The fixed proof is capped at the earlier of request expiry or300seconds. It exercises Docker UID separation/ledger denial, Stop/repeated Stop, expiry, revocation, hung worker, controller exit and unexpected watchdog-process crash/restart. It uses no private app source, Expo login, tunnel, account state or public port. Preserve actual logs, run/attempt, control provenance, cleanup and initial-state restoration evidence. A failure blocks activation; do not blindly retry.

An actual external Codespace Shutdown/readback and restoration check remains separately necessary. The local proof's `remoteCodespaceStopAccepted=false` is intentional. A local PASS cannot set hostedAcceptance by itself.

## 5. Prepare exact source and obtain fresh Owner approval

Dispatch `codespaces_prepare` with an explicit PR and exact head. Use a genuine, eligible, Owner-authored same-repository Draft or Ready PR based on current main. The special case for merged PR 3 applies only while its own merge commit is current main. Once main advances, including when a corrective PR lands, deliver the new signed control revision, preserve the existing protected ledger and obtain fresh preparation and a new source grant for an eligible open PR. Stop the active generation and verify Shutdown before main advances. If main has already advanced with a running session, use the documented emergency Shutdown and reconcile cleanup before reuse.

Preparation never wakes the target. It authenticates the Owner run, exact source and repository-variable identity; clones only fixed-repository Git data with hooks/config helpers disabled; captures all tracked blobs; prepares frozen pnpm dependencies in an unprivileged credential-free container with lifecycle scripts/pnpmfile disabled; seals source/dependencies; creates/reconciles the independent watchdog and waits for verified health. It returns `inputsSha256`. Existing sessions must first be stopped. Every source preparation needs a fresh dispatch; a consumed envelope cannot create packages again. A source change requires a fresh package, independent advisory reviews and Owner grant.

Retain real Engineering/Security/DevOps review session IDs, exact source SHA, evidence SHA256 and blocker dispositions. The approval JSON is:

```json
{
  "inputsSha256": "<actual prepare receipt SHA256>",
  "residualCredentialExposureAccepted": true,
  "advisoryReviews": [
    {
      "role": "Engineering",
      "session": "<actual non-implementing session>",
      "head": "<exact source SHA>",
      "evidenceSha256": "<actual evidence hash>",
      "blockingFindings": 0,
      "relationship": "non-implementing"
    },
    {
      "role": "Security",
      "session": "<actual distinct session>",
      "head": "<exact source SHA>",
      "evidenceSha256": "<actual evidence hash>",
      "blockingFindings": 0,
      "relationship": "non-implementing"
    },
    {
      "role": "DevOps",
      "session": "<actual distinct session>",
      "head": "<exact source SHA>",
      "evidenceSha256": "<actual evidence hash>",
      "blockingFindings": 0,
      "relationship": "non-implementing"
    }
  ]
}
```

This template is not issued authorization. The authenticated Owner explicitly accepts reviewed-source credential exposure under the approved Hybrid model. Source code can read/exfiltrate the worker's Expo account state; reviewed-source execution is not credential isolation. Filesystem cleanup does not revoke externally copied Expo tokens. Do not activate if this acceptance is missing, review evidence is fabricated or a confirmed privilege/credential-boundary defect remains.

## 6. Activate configuration, then execute Live

Only after actual hosted proof and separate Owner approval: provision official Expo CLI account state into the planned root0600 template, verify matching Expo Go account where required, and update protected runtime `hostedAcceptance=true` and `liveEnabled=true` atomically. Preserve control SHA, installation digest, protected ownership and exact identity. The Owner separately enables protected `CODESPACES_LIVE_ENABLED=true`. These are configuration changes; no new signing service, custom manifest, relay or implementation project is required. Do not authenticate Expo during the pre-merge task.

Dispatch `codespaces_live` from current main with PR/head/approval. Only explicit Live may wake the exact dedicated target. Refresh, preparation and proof never wake it. The installed root launcher authenticates the artifact/run and admission again before giving a generation-only auth-home to the UID1000 isolated worker. Official `expo start --go --tunnel --port8084` manages the tunnel; no standalone ngrok service is used. No GitHub/Codespaces token or Docker socket enters the worker.

Receipt `RUNNING` requires exact Docker policy, Metro manifests and bounded independently fetched public Android/iOS bundles/assets with admitted Expo identity. The safe managed URL and locally rendered QR SVG appear in the workflow summary/artifact. QR formatting uses a hash-pinned pure-Python dependency without contacting a QR service. The graph limit is16assets/platform,128MiB total and bounded requests; exceeding it fails closed and needs diagnosis rather than silently skipping validation.

## 7. Accept reload, reuse, expiry and Stop

Record exact run/attempt, source, installation, grant/generation and expiry. A fresh workflow request has a nineteen-minute maximum session window; reuse/refresh does not extend the original grant. Live on the same healthy admitted package reuses the running generation. `codespaces_refresh` additionally requires that exact generation and cannot start/replace/wake a session. Reload is permitted; editing immutable reviewed source requires another preparation/review/grant. Do not promise unrestricted hot edits under the old grant.

On actual Android and physical iPhone, scan QR/open the managed URL, record Expo Go/OS/account versions, Welcome/navigation, reload, reconnect and supported Fast Refresh behavior. Capture failures separately from CLI health. Verify expiry and revocation actually terminate the worker/tunnel and remove its auth-home. Repeat Live -> orderly Stop -> Live with fresh grants; prove no wake after Stop without explicit Live approval.

For orderly `codespaces_stop`, supply the receipt's exact generation. Protected teardown/revocation, worker absence and auth-home cleanup precede external dedicated `Shutdown` verification. A stale generation must fail without stopping a newer session. If root/SSH is unavailable, explicitly choose `codespaces_emergency_stop`: this verifies machine Shutdown only and reports local ledger/home cleanup **unverified**. Reconcile protected state through watchdog recovery before subsequent Live; never call emergency Shutdown an orderly cleanup proof.

## 8. Rollback and remaining acceptance

On failure, use verified Stop, keep Live flags disabled, retain failed protected state/evidence and reconcile owned resources. Restore initial Codespace running/shutdown state, remove only verified session/proof resources and preserve user data. Do not reset ledgers or overwrite installed provenance. A control-plane upgrade requires reviewed signed-main delivery and fresh installation/proof, not replacing trusted files from a PR.

This milestone does not close Ready/Draft OTA on both platforms, Main Projects Card coexistence, actual EAS Android/iOS Cloud builds, protected Apple signing or physical Android/iPhone acceptance. Their existing PR3 requirements remain unchanged. No new PR or automatic merge is authorized.
