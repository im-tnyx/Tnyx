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

export async function requireHostedProject(project, token, request = fetch) {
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
        query:
          'query TnyxProjectIdentity($appId: String!) { app { byId(appId: $appId) { id fullName } } }',
        variables: { appId: project.EAS_PROJECT_ID },
      }),
      signal: AbortSignal.timeout(30_000),
    });
    if (!response.ok) throw new Error('response');
    const payload = await response.json();
    if (payload.errors?.length) throw new Error('graphql');
    return requireHostedProjectMetadata(payload.data?.app?.byId, project);
  } catch {
    // Never echo the response or token. A failed lookup cannot authorize publication.
    throw new Error('Authenticated Expo project identity check failed.');
  }
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  if (process.argv[2] !== 'emit' || !process.env.GITHUB_OUTPUT) {
    throw new Error('Use emit in the trusted admission job.');
  }
  const project = requireRuntimeProject();
  appendFileSync(
    process.env.GITHUB_OUTPUT,
    `owner=${project.EXPO_OWNER}\nslug=${project.EXPO_SLUG}\nproject_id=${project.EAS_PROJECT_ID}\n`,
  );
}
