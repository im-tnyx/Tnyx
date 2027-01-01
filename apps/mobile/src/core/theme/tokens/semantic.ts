import type { Preferences } from '../model';

// Primitive values feed the consumed foundation and semantic roles; accent never changes neutrals.
const neutral = {
  white: '#FFFFFF',
  pale: '#F5F5F5',
  grey: '#737373',
  charcoal: '#171717',
  black: '#090909',
} as const;
const accentPairs = {
  neutral: ['#171717', '#F5F5F5'],
  green: ['#166534', '#22C55E'],
  blue: ['#1D4ED8', '#3979FF'],
  violet: ['#6D28D9', '#A855F7'],
  teal: ['#115E59', '#14B8A6'],
  red: ['#B91C1C', '#FF3838'],
} as const;
export function semantic(
  mode: 'light' | 'dark',
  selected: Preferences['accent'],
) {
  const dark = mode === 'dark';
  return {
    canvas: dark ? neutral.black : neutral.pale,
    surface: dark ? neutral.charcoal : neutral.white,
    surfaceRaised: dark ? '#262626' : '#EDEDED',
    progressTrack: dark ? '#383838' : '#DEDEDE',
    surfaceBorder: dark ? '#A3A3A3' : neutral.grey,
    textPrimary: dark ? '#FAFAFA' : neutral.charcoal,
    textSecondary: dark ? '#D4D4D4' : '#404040',
    textMuted: dark ? '#A3A3A3' : '#525252',
    textSubtle: dark ? '#909090' : '#696969',
    actionPrimary: dark ? '#F5F5F5' : neutral.charcoal,
    actionForeground: dark ? neutral.black : neutral.white,
    accent: accentPairs[selected][dark ? 1 : 0],
    selectionTint: accentPairs[selected][dark ? 1 : 0] + (dark ? '1F' : '12'),
    onAccent: dark ? neutral.black : neutral.white,
    focusRing: accentPairs[selected][dark ? 1 : 0],
  };
}
