// Hosted Expo identity comes only from administratively controlled GitHub Variables.
// Validation proves consistency with that configuration, not an immutable project pin.
import { appendFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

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

export async function requireCloudEnvironment(project, token, request = fetch) {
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
  if (
    shared.some((v) => Object.hasOwn(project, v.name)) ||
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
      'Cloud preview public identity differs from the repository configuration.',
    );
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
  const project =
    process.argv[2] === 'emit-card'
      ? cardProject(process.env)
      : requireRuntimeProject();
  if (process.argv[2] === 'emit-preview') {
    const card = cardProject(process.env);
    if (card)
      appendFileSync(
        process.env.GITHUB_OUTPUT,
        `card_slug=${card.EXPO_SLUG}\ncard_project=${card.EAS_PROJECT_ID}\n`,
      );
  }
  if (!project) {
    console.log('::notice::Main Card pending dedicated project configuration.');
    process.exit(0);
  }
  appendFileSync(
    process.env.GITHUB_OUTPUT,
    `owner=${project.EXPO_OWNER}\nslug=${project.EXPO_SLUG}\nproject_id=${project.EAS_PROJECT_ID}\n`,
  );
}
