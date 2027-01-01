// Hosted Expo identity comes only from administratively controlled GitHub Variables.
// Validation proves consistency with that configuration, not an immutable project pin.
import { appendFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual } from 'node:util';

const name = /^[a-z0-9][a-z0-9_-]{0,127}$/;
const uuid =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const graphqlUrl = 'https://api.expo.dev/graphql';

export function requireRuntimeProject(env = process.env) {
  const project = {
    EXPO_OWNER: env.EXPO_OWNER,
    EXPO_SLUG: env.EXPO_SLUG,
    EAS_PROJECT_ID: env.EAS_PROJECT_ID,
  };
  if (
    Object.values(project).some((value) => typeof value !== 'string') ||
    !name.test(project.EXPO_OWNER ?? '') ||
    !name.test(project.EXPO_SLUG ?? '') ||
    !uuid.test(project.EAS_PROJECT_ID ?? '') ||
    /^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(project.EAS_PROJECT_ID)
  ) {
    throw new Error('Hosted Expo identity variables are missing or malformed.');
  }
  return project;
}

export function requirePreviewConfig(config, project) {
  if (
    config?.owner !== project.EXPO_OWNER ||
    config?.slug !== project.EXPO_SLUG ||
    config?.extra?.eas?.projectId !== project.EAS_PROJECT_ID ||
    config?.android?.package !== 'dev.tnyx.preview' ||
    config?.ios?.bundleIdentifier !== 'dev.tnyx.preview' ||
    config?.updates?.url !== `https://u.expo.dev/${project.EAS_PROJECT_ID}` ||
    config?.runtimeVersion?.policy !== 'sdkVersion' ||
    config?.android?.runtimeVersion !== undefined ||
    config?.ios?.runtimeVersion !== undefined ||
    !/^\d+\.\d+\.\d+$/.test(config?.sdkVersion ?? '')
  ) {
    throw new Error(
      'Resolved Expo config differs from trusted preview identity.',
    );
  }
  return config;
}

export function requireHostedProjectMetadata(metadata, project) {
  if (
    metadata?.id !== project.EAS_PROJECT_ID ||
    metadata?.fullName !== `@${project.EXPO_OWNER}/${project.EXPO_SLUG}`
  ) {
    throw new Error(
      'Authenticated Expo project metadata differs from trusted variables.',
    );
  }
  return metadata;
}

async function expoQuery(token, query, variables, request) {
  if (typeof token !== 'string' || !token.trim()) {
    throw new Error('Expo token unavailable in trusted publisher.');
  }
  let response;
  try {
    response = await request(graphqlUrl, {
      method: 'POST',
      headers: {
        authorization: `Bearer ${token}`,
        'content-type': 'application/json',
      },
      body: JSON.stringify({
        query,
        variables,
      }),
      signal: AbortSignal.timeout(30_000),
    });
    if (!response.ok) throw new Error('response');
    const payload = await response.json();
    if (payload.errors?.length) throw new Error('graphql');
    return payload.data?.app?.byId;
  } catch {
    // Never echo the response or token. A failed lookup cannot authorize publication.
    throw new Error('Authenticated Expo project identity check failed.');
  }
}

export async function requireHostedProject(project, token, request = fetch) {
  const app = await expoQuery(
    token,
    'query TnyxProjectIdentity($appId: String!) { app { byId(appId: $appId) { id fullName } } }',
    { appId: project.EAS_PROJECT_ID },
    request,
  );
  return requireHostedProjectMetadata(app, project);
}

export function requireCloudEnvironment(project, token, request = fetch) {
  return checkPreviewEnvironment(project, token, request, true);
}

// Even with --skip-bundler, EAS Update requests the preview environment.
// Updates may use only the admitted local identity, cloud builds also need
// the public trio configured on the service for remote compilation.
export function requireUpdateEnvironment(project, token, request = fetch) {
  return checkPreviewEnvironment(project, token, request, false);
}

async function checkPreviewEnvironment(project, token, request, cloudBuild) {
  // Use the regular environmentVariables field used by the pinned CLI. Read only
  // public identity values; inventory checks never request file contents.
  const app = await expoQuery(
    token,
    `query TnyxPreviewEnvironment($appId:String!,$names:[String!],$env:EnvironmentVariableEnvironment) {
    app { byId(appId:$appId) { id fullName
      inventory:environmentVariables(environment:$env) { name type visibility }
      identity:environmentVariables(filterNames:$names,environment:$env) { name scope type visibility value }
      ownerAccount { environmentVariables(environment:$env) { name type visibility } }
    } }
  }`,
    {
      appId: project.EAS_PROJECT_ID,
      names: Object.keys(project),
      env: 'preview',
    },
    request,
  );
  requireHostedProjectMetadata(app, project);
  const shared = app.ownerAccount?.environmentVariables;
  if (
    !Array.isArray(shared) ||
    !Array.isArray(app.inventory) ||
    !Array.isArray(app.identity) ||
    [...shared, ...app.inventory].some(
      (v) =>
        v?.visibility !== 'PUBLIC' ||
        v.type !== 'STRING' ||
        !(
          Object.hasOwn(project, v.name) ||
          /^EXPO_PUBLIC_[A-Z0-9_]+$/.test(v.name)
        ),
    )
  )
    throw Error('Preview environment contains unreviewed build inputs.');
  const projectKeys = app.inventory
    .filter((v) => Object.hasOwn(project, v.name))
    .map((v) => v.name);
  if (shared.some((v) => Object.hasOwn(project, v.name)))
    throw Error('Account identity may not shadow the project.');
  if (!cloudBuild && !projectKeys.length && !app.identity.length) return;
  if (
    projectKeys.length !== 3 ||
    new Set(projectKeys).size !== 3 ||
    app.identity.length !== 3 ||
    Object.entries(project).some(
      ([name, value]) =>
        !app.identity.some(
          (v) =>
            v.name === name &&
            v.scope === 'PROJECT' &&
            v.visibility === 'PUBLIC' &&
            v.type === 'STRING' &&
            v.value === value,
        ),
    )
  )
    throw Error(
      'Preview public identity differs from the repository configuration.',
    );
}

export function resolveDeliveryIdentity(env = process.env) {
  const primary = requireRuntimeProject(env);
  const mode = env.EXPO_MAIN_CARD_MODE;
  if (mode !== undefined && typeof mode !== 'string') {
    throw new Error('Invalid main card mode.');
  }
  if (mode && !['shared', 'dedicated', 'disabled'].includes(mode)) {
    throw new Error('Invalid main card mode.');
  }
  const slug = env.EXPO_CARD_SLUG;
  const id = env.EAS_CARD_PROJECT_ID;
  const absentSlug = slug === undefined || slug === '';
  const absentId = id === undefined || id === '';
  if (absentSlug !== absentId) throw new Error('Incomplete card identity.');
  const card = absentSlug
    ? null
    : requireRuntimeProject({
        ...primary,
        EXPO_SLUG: slug,
        EAS_PROJECT_ID: id,
      });
  const sameSlug = card && card.EXPO_SLUG === primary.EXPO_SLUG;
  const sameId = card && card.EAS_PROJECT_ID === primary.EAS_PROJECT_ID;
  if (card && Boolean(sameSlug) !== Boolean(sameId)) {
    throw new Error('Inconsistent card identity.');
  }
  const resolvedMode = mode || (card ? 'dedicated' : 'disabled');
  if (resolvedMode === 'shared') {
    if (card && !sameSlug) throw new Error('Shared card identity differs.');
    return { mode: resolvedMode, primary, card: card || { ...primary } };
  }
  if (resolvedMode === 'dedicated' && (!card || sameSlug)) {
    throw new Error('Dedicated card identity must be distinct.');
  }
  return {
    mode: resolvedMode,
    primary,
    card: resolvedMode === 'disabled' ? null : card,
  };
}

export function cardProject(env) {
  const primary = requireRuntimeProject(env);
  if (!env.EXPO_CARD_SLUG && !env.EAS_CARD_PROJECT_ID) return null;
  const card = requireRuntimeProject({
    ...primary,
    EXPO_SLUG: env.EXPO_CARD_SLUG,
    EAS_PROJECT_ID: env.EAS_CARD_PROJECT_ID,
  });
  if (
    card.EAS_PROJECT_ID === primary.EAS_PROJECT_ID ||
    card.EXPO_SLUG === primary.EXPO_SLUG
  )
    throw Error(
      'The main card requires a distinct project in the configured Expo account.',
    );
  return card;
}

// The two publisher entry points also accept an already admitted context in tests.
// Never infer a missing context from ambient variables in a credentialed operation.
export function requireDeliveryContext(delivery) {
  if (!delivery?.mode || !delivery.primary || !Object.hasOwn(delivery, 'card'))
    throw Error('Admitted delivery context required.');
  const resolved = resolveDeliveryIdentity({
    ...requireRuntimeProject(delivery.primary),
    EXPO_MAIN_CARD_MODE: delivery.mode,
    EXPO_CARD_SLUG: delivery.card?.EXPO_SLUG,
    EAS_CARD_PROJECT_ID: delivery.card?.EAS_PROJECT_ID,
  });
  if (!isDeepStrictEqual(delivery, resolved))
    throw Error('Conflicting admitted delivery context.');
  return resolved;
}

// Publisher inputs are resolved admission outputs, including the selected Card pair.
export function admittedDelivery(env) {
  if (
    !env.EXPO_MAIN_CARD_MODE ||
    !Object.hasOwn(env, 'EXPO_CARD_SLUG') ||
    !Object.hasOwn(env, 'EAS_CARD_PROJECT_ID')
  )
    throw Error('Missing admitted delivery outputs.');
  const delivery = resolveDeliveryIdentity(env);
  if (
    (env.EXPO_CARD_SLUG || '') !== (delivery.card?.EXPO_SLUG || '') ||
    (env.EAS_CARD_PROJECT_ID || '') !== (delivery.card?.EAS_PROJECT_ID || '')
  ) {
    throw Error('Admitted Card outputs differ from resolved destination.');
  }
  return delivery;
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  if (
    !['emit', 'emit-card', 'emit-preview'].includes(process.argv[2]) ||
    !process.env.GITHUB_OUTPUT
  ) {
    throw new Error('Use emit in the trusted admission job.');
  }
  const command = process.argv[2];
  const delivery =
    command === 'emit' ? null : resolveDeliveryIdentity(process.env);
  const primary = delivery?.primary ?? requireRuntimeProject();
  const outputs = {
    owner: primary.EXPO_OWNER,
    slug: primary.EXPO_SLUG,
    project_id: primary.EAS_PROJECT_ID,
  };
  if (delivery)
    Object.assign(outputs, {
      mode: delivery.mode,
      card_slug: delivery.card?.EXPO_SLUG ?? '',
      card_project: delivery.card?.EAS_PROJECT_ID ?? '',
    });
  for (const [key, value] of Object.entries(outputs))
    appendFileSync(process.env.GITHUB_OUTPUT, key + '=' + value + '\n');
}
