# TNYX onboarding preview

## Checkpoint

- Task `TNYX-ONBOARDING-01`, assignment `TNYX-ONBOARDING-01-PUBLISH`. Self-review on `im-tnyx/Tnyx` branch `feat/onboarding`. The owner authorized committing the accumulated work, signing both commits and pushing this branch only.
- Observed main and original local base `ba6b609e9ae326c71d4f7d1cc33495999913f02e`. Codex Local committed the [Expo correction](expo-final-correction.md) at `919c0ceda0979b9ffb3cb53a403d259f31c3eb9a` before the UI checkpoint. Read back the branch head after publication.
- Earlier Codex sessions developed the Core controls and onboarding preview with the owner. Earlier contributor identities beyond those recorded are unknown. Codex Local coordinated the shared-wheel work and this publication. One working tree was observed with no conflicting writes. No independent review of the combined revision is recorded.
- No open delivery PR was observed. Issue and Project sync are outside this assignment. Protected workflow review, merge, activation and production acceptance remain separate.

## Scope and decisions

- Keep one persistent sheet for preview login, signup and setup. The [flow configuration](../../../apps/mobile/src/features/onboarding/onboardingConfig.ts) controls order, progress and completion. Registered setup has no Skip. Guest setup offers units and an optional goal without account questions.
- Keep the sample draft in memory. Opening blank Home clears the draft. No real authentication, verification messages or profile writes are connected.
- Reuse [Core UI](../../../apps/mobile/src/core/ui/index.ts) for the sheet, controls and Material Symbols. Date, height and weight use the shared wheel with one selection band. Unit switches must preserve the underlying measurement.

## Validation and handoff

- The mobile test suite passed 107 tests. TypeScript and ESLint passed. The staged Expo correction passed all 101 mobile infrastructure tests in the offline Linux environment. Windows alone could not create two symlink fixtures.
- Recheck with `node --test tests/*.test.cjs`, `pnpm typecheck` and `pnpm lint` in `apps/mobile`. Run `node --test scripts/mobile/tests/*.test.mjs` from the repository root on Linux. Scan the exact commits with the [attribution guard](../../../docs/security/COMMIT-ATTRIBUTION-GUARD.md) before publication.
- Next product check is date scrolling and measurement unit switches on a physical iPhone. Use sample values. See the [mobile preview guide](../../../docs/development/mobile-preview.md).
