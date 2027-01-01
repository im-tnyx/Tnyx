export const modes = ['system', 'light', 'dark'] as const;
export const accents = [
  'neutral',
  'green',
  'blue',
  'violet',
  'teal',
  'red',
] as const;
export const fonts = ['system', 'inter', 'nunito'] as const;
export const surfaces = ['solid', 'glass'] as const;
export type Preferences = {
  mode: (typeof modes)[number];
  accent: (typeof accents)[number];
  font: (typeof fonts)[number];
  surface: (typeof surfaces)[number];
};
export const defaults: Preferences = {
  mode: 'system',
  accent: 'neutral',
  font: 'system',
  surface: 'solid',
};
export function readStoredPreferences(raw: string | null): {
  ok: boolean;
  preferences: Preferences;
} {
  if (raw === null) return { ok: true, preferences: { ...defaults } };
  try {
    if (raw.length > 4096) return { ok: false, preferences: { ...defaults } };
    const data: unknown = JSON.parse(raw);
    if (
      !data ||
      typeof data !== 'object' ||
      Array.isArray(data) ||
      !('version' in data) ||
      data.version !== 1
    )
      return { ok: false, preferences: { ...defaults } };
    const d = data as Record<string, unknown>;
    return {
      ok: true,
      preferences: {
        mode: modes.find((x) => x === d.mode) ?? defaults.mode,
        accent: accents.find((x) => x === d.accent) ?? defaults.accent,
        font: fonts.find((x) => x === d.font) ?? defaults.font,
        surface: surfaces.find((x) => x === d.surface) ?? defaults.surface,
      },
    };
  } catch {
    return { ok: false, preferences: { ...defaults } };
  }
}
export function parsePreferences(raw: string | null): Preferences {
  return readStoredPreferences(raw).preferences;
}
export const resolveMode = (
  mode: Preferences['mode'],
  os: string | null | undefined,
): 'light' | 'dark' =>
  mode === 'system' ? (os === 'dark' ? 'dark' : 'light') : mode;
export const resolveSurface = (
  selected: Preferences['surface'],
  available: boolean,
  reduceTransparency: boolean,
) =>
  selected === 'glass' && available && !reduceTransparency ? 'glass' : 'solid';
